"""Read reviewed university facts; constrain model highlights to exact evidence spans."""
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from ..domain.models import Evidence
from ..domain.profile import NAMES
from .response_cache import ResponseCache


class ProfileTool:
    def __init__(self, knowledge, model):
        self.knowledge = knowledge
        self.model = model
        self.cache = ResponseCache()

    def run(self, state):
        intent = state["profile"]
        en = state["language"] == "en"
        category = intent.category
        steps, usage, items, missing, hashes = [], {}, [], [], []
        started = time.monotonic()

        def record(tool, reason, result):
            nonlocal started
            elapsed = int((time.monotonic() - started) * 1000)
            steps.append(dict(tool=tool, reason=reason, duration_ms=elapsed, result=result))
            self.knowledge.log_step(state["session_id"], tool, reason, elapsed, result)
            started = time.monotonic()

        today = datetime.now(ZoneInfo("Asia/Seoul")).date()
        rows = self.knowledge.university_profiles(intent.schools, category, intent.campus)
        for school, _, campus, scope, ko, eng, url, verified, digest in rows:
            if not 0 <= (today - verified).days <= (31 if category in {"contact", "research"} else 183):
                continue
            hashes.append((digest, verified.isoformat()))
            items.append(Evidence(source=school, title=NAMES[school][en], snippet=eng if en else ko,
                                  url=url, collected_at=verified.isoformat(), score=1,
                                  source_type=scope, retrieval_method="university_profile"))
        record("university_profile", "Read reviewed records matching school, category and campus",
               {**intent.slots(), "hits": len(items), "urls": [i.url for i in items]})
        for school in intent.schools:
            if not any(i.source == school for i in items):
                missing.append(NAMES[school][en])
        lines = []
        emphasis = {}
        if intent.specific:
            lines.append("I cannot verify a program-specific policy. Only university-wide information is available."
                         if en else "해당 대학원·학과의 별도 기준은 확인되지 않습니다. 아래는 학교 전체에 대한 설명입니다.")
        if missing:
            lines.append(("No verified current record for " if en else "확인 가능한 최신 자료가 없습니다 · ") + ", ".join(missing))
        summarize = intent.compare or re.search(r"핵심|요약|summari[sz]e|highlights", state["question"], re.I)
        if summarize and items and not missing and category in {"ideal_candidate", "mission", "vision", "research"} and self.model:
            key = (category, tuple(intent.schools), en, intent.compare)
            cached = self.cache.get(key, hashes)
            if cached:
                emphasis = cached["phrases"]
                record("profile_cache", "Identical reviewed facts and language", {"hit": True})
            else:
                texts = {str(i): item.snippet for i, item in enumerate(items, 1)}
                state["progress"]("answer", "Qwen이 학교별 핵심 표현을 확인하고 있습니다")
                try:
                    choices, usage = self.model.profile_json("highlights", texts)
                except Exception as exc:
                    choices, usage = {}, {"error": type(exc).__name__}
                valid = all(isinstance(choices.get(k), str) and 2 <= len(choices[k].strip()) <= min(32, len(value) // 2)
                            and choices[k] in value for k, value in texts.items())
                if valid:
                    emphasis = {k: choices[k] for k in texts}
                    self.cache.put(key, hashes, {"answer": " ".join(f"{v} [{k}]" for k, v in texts.items()),
                                                 "phrases": emphasis, "sources": [i.url for i in items]})
                record("profile_summary", "Only use model phrases copied from the corresponding source",
                       {"validated": valid, "usage": usage, "prompt_version": "profile/v1"})
        facts = []
        for i, item in enumerate(items, 1):
            phrase = emphasis.get(str(i))
            body = item.snippet.replace(phrase, f"**{phrase}**", 1) if phrase else item.snippet
            facts.append(f"{item.title} · {body} [{i}]")
        if intent.compare and len(facts) >= 2:
            lines.append("\n".join(f"- {fact}" for fact in facts))
        else:
            lines.extend(facts)
        if category in {"ideal_candidate", "mission", "vision"} and items:
            lines.append("These university goals do not establish graduate admissions criteria." if en else
                         "학교의 교육 방향만으로 대학원 선발 기준을 판단할 수 없습니다.")
        return {"result": {"answer": "\n\n".join(lines), "sources": [i.json() for i in items],
                           "steps": steps, "usage": usage}}
