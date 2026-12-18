"""LangGraph orchestration; dependencies enter through domain ports."""

import re
import time
from typing import Any, Callable, TypedDict
from urllib.parse import urlparse

from langgraph.graph import END, START, StateGraph

from ..domain.profile import HYBRID, topics
from ..domain import requirements
from ..domain.models import Evidence, KnowledgePort, ModelPort
from ..domain.language import is_english, localize_weekdays
from ..domain.question import admissions_question
from ..domain.context import resolve_followup
from ..domain.scope import STATUS, ROUND_ONLY
from ..domain.dates import schedule_fields, schedule_value


URL = re.compile(r"https://[^\s<>\]\)]+")
YEAR = re.compile(r"20\d{2}")
SCHOOL = re.compile(r"서울대|서울대학교|고려대|고려대학교|UNIST|유니스트|울산과학기술원|SNU|Seoul National|Korea University", re.I)
REFRESH = re.compile(r"갱신|재수집|수집해|새로고침|다시\s*읽|다시\s*가져|refresh|re-crawl|update", re.I)
OFFTOPIC = re.compile(r"\b(?:cafeteria|lunch|menu|weather|stock price|restaurants?|dining)\b|급식|식당|음식점|맛집|날씨", re.I)


def schedule_answer(query: str, evidence: list[Evidence], english: bool):
    fields = schedule_fields(query)
    labels = {"application": ("원서접수", "Application window"),
              "documents": ("서류제출 마감", "Document deadline"),
              "results": ("최종합격자 발표 예정", "Scheduled final results")}
    rounds = {"first": ("1차", "First round"), "second": ("2차", "Second round")}
    lines, missing = [], []

    def display(value):
        if english:
            return value.strip()
        day, _, hour = value.strip().partition(" ")
        year, month, d = day.split("-")
        return f"{year}년 {int(month)}월 {int(d)}일" + (f" {hour}" if hour else "")

    for key in dict.fromkeys(item.admission_round for item in evidence):
        prefix = rounds[key][english] + " " if key in rounds else ""
        for field in fields:
            label = prefix + labels[field][english]
            for n, item in enumerate(evidence, 1):
                if item.admission_round != key:
                    continue
                value = schedule_value(field, item.snippet)
                if not value:
                    continue
                if field == "application":
                    start, end = map(display, value.split(" to "))
                    if english:
                        line = f"{label}: {start} through {end}."
                    elif prefix:
                        line = f"{label}: {start}부터 {end}까지."
                    else:
                        line = f"원서접수 기간은 {start}부터 {end}까지입니다."
                else:
                    line = f"{label}: {display(value)}."
                lines.append(f"{line} [{n}]")
                break
            else:
                missing.append(label)
                lines.append(f"I could not verify {label}." if english else f"{label} 일정을 확인하지 못했습니다.")
    if not lines:
        return None, []
    if len(missing) == len(lines):
        lines[-1] += " [1]"
    return "\n".join(lines), missing


def asked_year(text: str):
    return YEAR.search(URL.sub("", text))


def redact_user_supplied_external_urls(answer: str, question: str, evidence: list[Evidence]) -> str:
    source_hosts = {urlparse(item.url).hostname for item in evidence}
    for supplied in URL.findall(question):
        host = urlparse(supplied).hostname
        if host and host not in source_hosts:
            answer = answer.replace(supplied, "[외부 주소 생략]")
            answer = answer.replace(host, "[외부 도메인 생략]")
    return answer


def complete_grounded_item_list(question: str, answer: str, evidence: list[Evidence]) -> str:
    """Recover an explicit source list when a short Qwen answer omits the items."""
    if is_english(question) or not re.search(r"어떤\s*항목|무슨\s*항목", question):
        return answer
    for number, item in enumerate(evidence, 1):
        for match in re.finditer(r"\(([^()]{10,400})\)", item.snippet):
            items = [part.strip() for part in match.group(1).split("/") if part.strip()]
            if len(items) >= 3 and sum(part in answer for part in items) < 2:
                return f"공식 공지는 {', '.join(items)} 항목을 안내합니다. [{number}]"
    return answer


class AgentState(TypedDict, total=False):
    session_id: str
    question: str
    history: list[dict[str, str]]
    tool: str
    args: dict[str, Any]
    reason: str
    evidence: list[Evidence]
    answer: str
    steps: list[dict[str, Any]]
    usage: dict[str, int]
    progress: Callable[[str, str], None]


class AdmissionsAgent:
    def __init__(self, knowledge: KnowledgePort, model: ModelPort):
        self.knowledge = knowledge
        self.model = model
        graph = StateGraph(AgentState)
        graph.add_node("decide", self._decide)
        graph.add_node("execute", self._execute)
        graph.add_node("respond", self._respond)
        graph.add_edge(START, "decide")
        graph.add_conditional_edges("decide", lambda state: "respond" if state["tool"] in {"clarify", "unsupported", "offtopic"} else "execute")
        graph.add_edge("execute", "respond")
        graph.add_edge("respond", END)
        self.graph = graph.compile()

    def _decide(self, state):
        question = admissions_question(state["question"])
        history = state.get("history", [])
        if OFFTOPIC.search(question):
            return {"tool": "offtopic", "args": {}, "reason": "Question is outside graduate admissions", "usage": {}}
        if re.search(r"KAIST|POSTECH|연세대|Yonsei|한양대|Hanyang|성균관대|Sungkyunkwan", question, re.I):
            return {"tool": "unsupported", "args": {}, "reason": "University outside the indexed sources", "usage": {}}
        if len(question) < 3 or (not history and not URL.search(question) and not asked_year(question)
                                 and not re.search(r"서울대|고려대|UNIST|유니스트|울산과학기술원|SNU|Seoul National|Korea University|어느|which", question, re.I)
                                 and re.search(r"입학|대학원|admission", question, re.I)):
            return {"tool": "clarify", "args": {}, "reason": "School or admission year is missing", "usage": {}}
        started = time.monotonic()
        if REFRESH.search(question) and URL.search(question):
            tool, args, reason, usage = "refresh_official_page", {"url": URL.search(question).group(0)}, "User explicitly requested a page refresh", {}
        elif STATUS.search(question):
            tool, args, reason, usage = "get_system_status", {}, "User asked for the bot's operational status", {}
        elif (history and ROUND_ONLY.fullmatch(question)) or SCHOOL.search(question) or asked_year(question) or (history and re.search(r"^(그럼|그러면|what about|how about|and )", question, re.I)):
            tool, args, reason, usage = "search_kb", {"query": question}, "Admission question: search indexed official evidence", {}
        else:
            try:
                tool, args, reason, usage = self.model.choose(question, history)
            except Exception as exc:
                tool, args, reason, usage = "search_kb", {"query": question}, f"Router unavailable; safe search fallback ({type(exc).__name__})", {}
            if tool == "get_system_status":
                tool, args, reason = "search_kb", {"query": question}, "No explicit status request"
            if tool == "refresh_official_page" and not (REFRESH.search(question) and URL.search(question)):
                tool, args, reason = "search_kb", {"query": question}, "No explicit official URL; search existing evidence"
        contextual = resolve_followup(question, history) if tool == "search_kb" else question
        if contextual != question:
            args["query"] = contextual
            reason = "Carry forward the prior admission context into this follow-up"
        if tool == "search_kb" and not isinstance(args.get("query"), str):
            args["query"] = question
        elapsed = int((time.monotonic() - started) * 1000)
        step = {"tool": "route", "reason": reason, "duration_ms": elapsed, "result": tool}
        steps = [step]
        if contextual != question:
            steps.append({"tool": "context_resolve", "reason": "Recover school, year, and topic from session history",
                          "duration_ms": 0, "result": {"query": contextual}})
            self.knowledge.log_step(state["session_id"], "context_resolve",
                                    "Recover school, year, and topic from session history", 0,
                                    {"query": contextual})
        self.knowledge.log_step(state["session_id"], "route", reason, elapsed, {"selected": tool})
        return {"tool": tool, "args": args, "reason": reason, "steps": steps, "usage": usage}

    def _execute(self, state):
        name = state["tool"]
        progress = state.get("progress", lambda *_: None)
        progress("retrieval", {"search_kb": "PostgreSQL 벡터·키워드 검색과 재정렬을 진행하고 있습니다",
                               "refresh_official_page": "승인된 공식 페이지를 다시 수집하고 있습니다",
                               "get_system_status": "시스템 상태를 확인하고 있습니다"}.get(name, "도구를 실행하고 있습니다"))
        reason = state["reason"]
        args = state.get("args", {})
        steps = list(state.get("steps", []))
        started = time.monotonic()
        evidence: list[Evidence] = []
        result: dict[str, Any]
        try:
            if name == "refresh_official_page":
                url = str(args.get("url") or "")
                result = self.knowledge.refresh(url)
                refresh_result = result
                elapsed = int((time.monotonic() - started) * 1000)
                steps.append({"tool": name, "reason": reason, "duration_ms": elapsed, "result": result})
                self.knowledge.log_step(state["session_id"], name, reason, elapsed, result)
                started = time.monotonic()
                direct = self.knowledge.by_url(url)
                related = self.knowledge.search(result["title"], limit=3)
                evidence = ([direct] if direct else []) + [item for item in related if item.url != url][:2]
                name = "search_kb"
                reason = "Search after refreshing the official page"
                result = {"hits": len(evidence), "sources": [{"url": e.url, "score": e.score} for e in evidence]}
                args = {**args, "refresh_result": refresh_result}
            elif name == "get_system_status":
                result = self.knowledge.status()
            else:
                query = str(args.get("query") or state["question"])[:1000]
                candidates = self.knowledge.search(query, limit=10)
                if kind := requirements.topic(query):
                    candidates = [item for item in candidates if requirements.relevant(item, kind)]
                for topic in topics(query):
                    if topic in HYBRID:
                        candidates = [item for item in candidates if re.search(HYBRID[topic], item.context_text or item.snippet, re.I)]
                year = asked_year(query)
                if year:
                    candidates = [item for item in candidates if item.academic_year == int(year.group())]
                fields = schedule_fields(query)
                if fields:
                    matching = [item for item in candidates if any(schedule_value(f, item.snippet) for f in fields)]
                    evidence = matching or candidates[:1]
                else:
                    evidence = candidates[:3]
                if re.search(r"지원\s*자격|eligibility", query, re.I) and evidence and evidence[0].source_type == "pdf" and re.search(r"지원\s*자격", evidence[0].snippet):
                    evidence = evidence[:1]
                result = {"query": query, "hits": len(evidence), "sources": [
                    {"url": e.url, "score": e.score, "anchor": e.chunk_index,
                     "chunks": e.context_indices, "pages": e.context_pages} for e in evidence]}
            elapsed = int((time.monotonic() - started) * 1000)
            steps.append({"tool": name, "reason": reason, "duration_ms": elapsed, "result": result})
            self.knowledge.log_step(state["session_id"], name, reason, elapsed, result)
            return {"evidence": evidence, "steps": steps, "args": {**args, "tool_result": result}}
        except Exception as exc:
            elapsed = int((time.monotonic() - started) * 1000)
            result = {"error": str(exc) if isinstance(exc, (ValueError, PermissionError)) else type(exc).__name__}
            steps.append({"tool": name, "reason": reason, "duration_ms": elapsed, "result": result})
            self.knowledge.log_step(state["session_id"], name, reason, elapsed, result)
            return {"evidence": [], "steps": steps, "args": {**args, "tool_result": result}}

    def _respond(self, state):
        question = state["question"]
        english = is_english(question)
        if state["tool"] == "clarify":
            answer = "Which university and admission year are you asking about?" if english else "어느 대학의 몇 학년도 입학 정보를 찾으시나요?"
            return {"answer": answer, "evidence": [], "steps": state.get("steps", []), "usage": state.get("usage", {})}
        if state["tool"] == "unsupported":
            answer = ("현재 서울대·고려대·UNIST 자료만 색인되어 있어 해당 대학의 입시 정보는 확인할 수 없습니다."
                      if not english else "Only SNU, Korea University, and UNIST are indexed, so I cannot verify that university's admission information.")
            return {"answer": answer, "evidence": [], "steps": state.get("steps", []), "usage": state.get("usage", {})}
        if state["tool"] == "offtopic":
            answer = ("색인된 자료는 대학원 입학 공지입니다. 급식 메뉴 등 관련 없는 정보는 확인할 수 없습니다."
                      if not english else "The indexed sources cover graduate admissions. I cannot verify cafeteria menus or other unrelated information.")
            return {"answer": answer, "evidence": [], "steps": state.get("steps", []), "usage": state.get("usage", {})}
        result = state.get("args", {}).get("tool_result", {})
        if "error" in result:
            answer = f"확인 중 오류가 발생했습니다: {result['error']}" if not english else f"The check failed: {result['error']}"
            return {"answer": answer}
        if state["tool"] == "get_system_status":
            data = result
            answer = (f"저장 문서 {sum(data['documents'].values())}건, 임베딩 청크 {data['embedded_chunks']}/{data['chunks']}개입니다. 생성 모델은 {data['generation_model']}, 실행 상태는 {data['runtime']}입니다."
                      if not english else f"There are {sum(data['documents'].values())} documents and {data['embedded_chunks']}/{data['chunks']} embedded chunks. Model: {data['generation_model']}; runtime: {data['runtime']}.")
            return {"answer": answer, "evidence": []}
        evidence = state.get("evidence", [])
        requested_year = asked_year(str(state.get("args", {}).get("query") or question))
        if not evidence or (requested_year and not any(e.academic_year == int(requested_year.group()) for e in evidence)):
            answer = ("요청하신 학년도에 대해 확인된 공식 근거가 없습니다. 학교와 전형을 구체적으로 알려주시거나 공식 입학 공지를 확인해 주세요."
                      if not english else "I could not verify this admission year from the indexed official notices. Please specify the university and program or check the official admissions page.")
            query = str(state.get("args", {}).get("query") or question)
            if requirements.topic(query) or any(k in HYBRID for k in topics(query)):
                answer = ("No matching official information was found in the indexed documents." if english else
                          "색인된 공식 자료에서 해당 항목을 확인하지 못했습니다.")
            if schedule_fields(query):
                answer = ("I could not verify a schedule matching the requested intake and round in the indexed sources."
                          if english else "요청하신 학년도·학기·차수에 맞는 일정을 색인된 공식 자료에서 확인하지 못했습니다.")
            return {"answer": answer, "evidence": []}
        direct, missing = schedule_answer(str(state.get("args", {}).get("query") or question), evidence, english=english)
        if direct is not None:
            steps = list(state.get("steps", []))
            reason = "Return verified application dates from the cited excerpt, or state that they are missing"
            steps.append({"tool": "date_grounding", "reason": reason, "duration_ms": 0, "result": {"verified": not missing, "missing": missing}})
            self.knowledge.log_step(state["session_id"], "date_grounding", reason, 0, {"verified": not missing, "missing": missing})
            return {"answer": direct, "steps": steps, "usage": state.get("usage", {})}
        started = time.monotonic()
        state.get("progress", lambda *_: None)("answer", "공식 근거를 바탕으로 로컬 Qwen이 답변을 생성하고 있습니다")
        try:
            carry_forward = state.get("reason", "").startswith("Carry forward")
            resolved = str(state.get("args", {}).get("query") or question)
            same_language = is_english(resolved) == english
            answer_question = (resolved if carry_forward and same_language else
                               admissions_question(question) if admissions_question(question) != question else question)
            answer_history = [] if carry_forward and same_language else state.get("history", [])
            answer, usage = self.model.answer(answer_question, answer_history, evidence)
            answer = localize_weekdays(answer, english)
            answer = complete_grounded_item_list(question, answer, evidence)
            answer = redact_user_supplied_external_urls(answer, question, evidence)
            if not answer:
                raise ValueError("empty model answer")
            citations = [int(n) for n in re.findall(r"\[(\d+)\]", answer)]
            if not citations or any(n < 1 or n > len(evidence) for n in citations):
                answer = ("모델 답변의 공식 근거 인용을 확인하지 못했습니다. 아래 출처 원문을 확인해 주세요."
                          if not english else "I could not verify the model's source citation. Please check the official sources below.")
        except Exception as exc:
            answer = ("근거 문서는 찾았지만 로컬 모델의 답변을 생성하지 못했습니다. 아래 원문을 확인해 주세요."
                      if not english else "I found source documents, but the local model could not generate an answer. Please check the sources below.")
            usage = {"error": type(exc).__name__}
        if state["tool"] == "refresh_official_page":
            refresh = state.get("args", {}).get("refresh_result", {})
            if refresh:
                if refresh["action"] == "unchanged":
                    prefix = "공식 공지를 다시 확인했습니다. 변경이 없어 기존 벡터를 유지했습니다." if not english else "I checked the official notice again. It has not changed, so the existing vectors remain valid."
                else:
                    action = "새로 수집" if refresh["action"] == "inserted" else "내용 갱신"
                    prefix = (f"공식 공지를 {action}하고 청크 {refresh['embedded_chunks']}개를 임베딩했습니다."
                              if not english else f"I {refresh['action']} the official notice and embedded {refresh['embedded_chunks']} chunks.")
                answer = prefix + "\n\n" + answer
        elapsed = int((time.monotonic() - started) * 1000)
        steps = list(state.get("steps", []))
        steps.append({"tool": "qwen_answer", "reason": "Generate a cited answer from retrieved official excerpts", "duration_ms": elapsed,
                      "result": {"model": self.model.model_name, "prompt_version": getattr(self.model, "prompt_version", "unknown"), "usage": usage}})
        self.knowledge.log_step(state["session_id"], "qwen_answer", "Generate cited answer", elapsed, usage)
        merged = dict(state.get("usage", {}))
        for key, value in usage.items():
            if isinstance(value, int):
                merged[key] = merged.get(key, 0) + value
        return {"answer": answer, "steps": steps, "usage": merged}

    def run(self, question: str, session_id: str, history: list[dict[str, str]] | None = None,
            progress: Callable[[str, str], None] | None = None):
        state = self.graph.invoke({"question": question, "session_id": session_id, "history": history or [],
                                   "steps": [], "evidence": [], "usage": {}, "progress": progress or (lambda *_: None)})
        return {"answer": state["answer"], "sources": [e.json() for e in state.get("evidence", [])],
                "steps": state.get("steps", []), "usage": state.get("usage", {})}
