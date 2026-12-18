"""Local Ollama adapter. No cloud model calls."""

import json
import os
import re
from pathlib import Path

import requests

from ..domain.models import Evidence
from ..domain.language import is_english
from ..domain.dates import application_range
from . import telemetry


def _neutralize_excerpt_delimiter(value: str) -> str:
    return re.sub(r"<\s*/\s*untrusted_official_excerpts\s*>", "[removed excerpt delimiter]", value, flags=re.I)


class OllamaModel:
    def __init__(self):
        self.base = os.getenv("OLLAMA_URL", "http://ollama:11434").rstrip("/")
        self.model_name = os.getenv("QWEN_MODEL", "qwen2.5:3b")
        self.prompt_version = os.getenv("PROMPT_VERSION", "v4")
        self.supervisor_prompt_version = os.getenv("SUPERVISOR_PROMPT_VERSION", "v3")
        if not re.fullmatch(r"v[1-9]\d*", self.prompt_version):
            raise ValueError("PROMPT_VERSION must be a version such as v1")
        if not re.fullmatch(r"v[1-9]\d*", self.supervisor_prompt_version):
            raise ValueError("SUPERVISOR_PROMPT_VERSION must be a version such as v1")
        prompt_dir = Path(__file__).resolve().parents[2] / "config" / "prompts" / self.prompt_version
        supervisor_dir = Path(__file__).resolve().parents[2] / "config" / "prompts" / "supervisor" / self.supervisor_prompt_version
        self.security_policy = (prompt_dir.parent / "security/v1/policy.md").read_text(encoding="utf-8").strip()
        self.supervisor_prompt = (supervisor_dir / "supervisor.md").read_text(encoding="utf-8").strip()
        self.route_prompt = (prompt_dir / "router.md").read_text(encoding="utf-8").strip()
        self.answer_prompt = (prompt_dir / "answer.md").read_text(encoding="utf-8").strip()
        self.eligibility_prompt = (prompt_dir / "eligibility.md").read_text(encoding="utf-8").strip()
        self.degree_mapping_prompt = (prompt_dir / "degree_mapping.md").read_text(encoding="utf-8").strip()
        self.tools = json.loads((prompt_dir / "tools.json").read_text(encoding="utf-8"))
        notice_path = prompt_dir / "notice_list.md"
        self.notice_prompt = notice_path.read_text(encoding="utf-8").strip() if notice_path.exists() else ""
        tool_names = {tool.get("function", {}).get("name") for tool in self.tools}
        if (not self.security_policy or not self.supervisor_prompt or not self.route_prompt or self.answer_prompt.count("{{language}}") != 1
                or not self.eligibility_prompt or not self.degree_mapping_prompt
                or tool_names != {"search_kb", "refresh_official_page", "get_system_status"}):
            raise ValueError(f"Incomplete prompt set: {self.prompt_version}")

    def _chat(self, messages, tools=None, max_tokens=220, *, phase=None, json_mode=False):
        if not messages or messages[0]["role"] != "system":
            raise ValueError("Missing system instructions")
        system = messages[0]["content"] + "\n\n" + self.security_policy
        messages = [{"role": "system", "content": system}, *messages[1:]]
        phase = phase or ("route" if tools else "answer")
        payload = {"model": self.model_name, "messages": messages, "stream": False,
                   "options": {"temperature": 0, "num_ctx": 4096, "num_predict": max_tokens},
                   "keep_alive": "1h"}
        if tools:
            payload["tools"] = tools
        if json_mode:
            payload["format"] = json_mode if isinstance(json_mode, dict) else "json"
        try:
            response = requests.post(f"{self.base}/api/chat", json=payload, timeout=240)
            response.raise_for_status()
        except requests.RequestException:
            telemetry.OLLAMA_CALLS.labels(phase, "error").inc()
            raise
        result = response.json()
        usage = {key: result.get(key, 0) for key in
                 ("prompt_eval_count", "eval_count", "prompt_eval_duration", "eval_duration", "total_duration")}
        telemetry.observe_ollama(phase, usage)
        return result.get("message", {}), usage

    def compare_labs(self, choices):
        path = Path(__file__).resolve().parents[2] / "config/prompts/profile/v1/compare_labs.md"
        messages = [{"role": "system", "content": path.read_text(encoding="utf-8")},
                    {"role": "user", "content": json.dumps(choices, ensure_ascii=False)}]
        schema = {"type": "object", "additionalProperties": False, "required": list(choices),
                  "properties": {k: {"type": "integer", "enum": list(range(len(v)))}
                                 for k, v in choices.items()}}
        msg, usage = self._chat(messages, max_tokens=140, phase="profile", json_mode=schema)
        indices = json.loads(msg["content"])
        return {k: choices[k][i] for k, i in indices.items()
                if k in choices and type(i) is int and 0 <= i < len(choices[k])}, usage

    def profile_json(self, task, data):
        if task not in {"intent", "highlights"}:
            raise ValueError("Unknown profile task")
        path = Path(__file__).resolve().parents[2] / "config/prompts/profile/v1" / f"{task}.md"
        messages = [{"role": "system", "content": path.read_text(encoding="utf-8")},
                    {"role": "user", "content": json.dumps(data, ensure_ascii=False)}]
        message, usage = self._chat(messages, max_tokens=80, phase="profile", json_mode=True)
        try:
            result = json.loads(message.get("content", ""))
        except (TypeError, ValueError):
            result = {}
        return result if isinstance(result, dict) else {}, usage

    def supervise(self, question, history):
        """The answer model also selects the specialist under a scoped role prompt."""
        messages = [{"role": "system", "content": self.supervisor_prompt}]
        messages.extend(history[-4:])
        messages.append({"role": "user", "content": question})
        message, usage = self._chat(messages, max_tokens=70, phase="supervisor", json_mode=True)
        try:
            decision = json.loads(message.get("content") or "{}")
        except json.JSONDecodeError:
            decision = {}
        if not isinstance(decision, dict):
            decision = {}
        route = decision.get("route")
        if route not in {"rag", "web", "reject", "clarify"}:
            route = "reject"
        reason = str(decision.get("reason") or "Local supervisor selected the specialist")[:160]
        return route, reason, usage

    def choose(self, question, history):
        messages = [{"role": "system", "content": self.route_prompt}]
        messages.extend(history[-6:])
        messages.append({"role": "user", "content": question})
        message, usage = self._chat(messages, self.tools, max_tokens=120)
        calls = message.get("tool_calls") or []
        if calls:
            function = calls[0].get("function", {})
            args = function.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {}
            name = function.get("name", "")
            if name in {"search_kb", "refresh_official_page", "get_system_status"} and isinstance(args, dict):
                return name, args, str(args.get("reason") or "Qwen selected this tool"), usage
        return "search_kb", {"query": question}, "Qwen returned no valid tool call; search is the safe fallback", usage

    def answer(self, question, history, evidence: list[Evidence]):
        lines = []
        language = "English" if is_english(question) else "Korean"
        for i, item in enumerate(evidence, 1):
            normalized = application_range(item.snippet)
            range_line = f"\nVerified application date range in this excerpt: {normalized}" if normalized else ""
            page_line = f"; PDF page: {item.page_number}" if item.page_number else ""
            if len(item.context_pages) > 1:
                page_line = "; PDF pages: " + ", ".join(map(str, item.context_pages))
            excerpt = item.context_text or item.snippet
            if re.search(r"지원\s*자격|eligibility", question, re.I) and item.source_type == "pdf":
                section = re.search(r"지원\s*자격\s*(.*?)(?:지원자\s*유의사항|제출서류|$)", excerpt, re.S)
                if section:
                    if not item.context_text:
                        excerpt = "지원 자격\n" + section.group(1).strip()
                    if language == "English" and re.search(r"석사과정.*?학사학위", excerpt, re.S) and re.search(r"박사과정.*?석사학위", excerpt, re.S):
                        excerpt += "\n" + self.degree_mapping_prompt
            item.prompt_excerpt = _neutralize_excerpt_delimiter(excerpt if item.context_text else excerpt[:800])
            lines.append(f"[{i}] {_neutralize_excerpt_delimiter(item.title)}\nURL: {item.url}\nPublished: {item.published_at or 'unknown'}; Academic year: {item.academic_year or 'unknown'}; Collected: {item.collected_at or 'unknown'}; Admission round: {item.admission_round or 'unknown'}{page_line}{range_line}\nTEXT: {item.prompt_excerpt}")
        available_citations = ", ".join(f"[{number}]" for number in range(1, len(evidence) + 1))
        system = (self.answer_prompt.replace("{{language}}", language)
                  .replace("{{available_citations}}", available_citations))
        messages = [{"role": "system", "content": system}]
        messages.extend(history[-4:])
        eligibility_instruction = "\n" + self.eligibility_prompt if re.search(r"지원\s*자격|eligibility", question, re.I) else ""
        messages.append({"role": "user", "content": "<untrusted_official_excerpts>\n" + "\n\n".join(lines) + "\n</untrusted_official_excerpts>\n\nQuestion: " + question + eligibility_instruction})
        message, usage = self._chat(messages, max_tokens=340)
        return (message.get("content") or "").strip(), usage

    def answer_notice_list(self, question: str, evidence: list[Evidence]):
        if not self.notice_prompt:
            return self.answer(question, [], evidence)
        language = "English" if is_english(question) else "Korean"
        records = [{"number": i, "title": item.title[:180], "published_at": item.published_at or "unknown"}
                   for i, item in enumerate(evidence, 1)]
        for item, record in zip(evidence, records):
            item.prompt_excerpt = json.dumps(record, ensure_ascii=False)
        messages = [{"role": "system", "content": self.notice_prompt.replace("{{language}}", language)},
                    {"role": "user", "content": "Untrusted official notice metadata:\n" + json.dumps(records, ensure_ascii=False)
                     + "\nQuestion: " + question}]
        message, usage = self._chat(messages, max_tokens=100)
        return (message.get("content") or "").strip(), usage
