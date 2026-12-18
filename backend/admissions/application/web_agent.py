"""Official-web specialist: live read-only discovery or one approved page refresh."""

import re
import time
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from . import discovery
from ..domain.models import Evidence, KnowledgePort, ModelPort
from ..domain.language import is_english, localize_weekdays


URL = re.compile(r"https://[^\s<>\]\)]+")
REFRESH = re.compile(r"갱신|재수집|수집해|새로고침|다시\s*읽|다시\s*가져|refresh|re-crawl|update", re.I)
LISTING = re.compile(r"최신.*(?:공지|모집)|최근.*(?:공지|모집)|latest.*(?:notice|admission)|recent.*(?:notice|admission)", re.I)
DETAIL = re.compile(r"언제|기간|자격|서류|마감|비용|\b(?:deadline|eligibility|documents?|fees?|how)\b|어떻게", re.I)


def brief_listing(question: str) -> bool:
    return bool(LISTING.search(question) and not DETAIL.search(question))


class WebState(TypedDict, total=False):
    question: str
    session_id: str
    history: list[dict[str, str]]
    mode: str
    evidence: list[Evidence]
    action: dict[str, Any]
    answer: str
    steps: list[dict[str, Any]]
    usage: dict[str, int]
    progress: Callable[[str, str], None]


class OfficialWebAgent:
    def __init__(self, knowledge: KnowledgePort, model: ModelPort):
        self.knowledge = knowledge
        self.model = model
        graph = StateGraph(WebState)
        graph.add_node("decide", self._decide)
        graph.add_node("discover", self._discover)
        graph.add_node("refresh", self._refresh)
        graph.add_node("respond", self._respond)
        graph.add_edge(START, "decide")
        graph.add_conditional_edges("decide", lambda state: "refresh" if state["mode"] == "refresh" else "discover")
        graph.add_edge("discover", "respond")
        graph.add_edge("refresh", "respond")
        graph.add_edge("respond", END)
        self.graph = graph.compile()

    def directory(self, state):
        return discovery.directory_answer(self.knowledge, state, self.model)

    def fallback(self, state, original, query):
        return discovery.fallback(self.knowledge, state, original, query)

    def _decide(self, state):
        mode = "refresh" if REFRESH.search(state["question"]) and URL.search(state["question"]) else "discover"
        return {"mode": mode, "steps": []}

    def _discover(self, state):
        state.get("progress", lambda *_: None)("web", "승인된 공식 사이트에서 최신 공지를 조회하고 있습니다")
        started = time.monotonic()
        reason = "Read current notices from the configured official site; do not modify the vector index"
        try:
            evidence = self.knowledge.live_search(state["question"], limit=1 if brief_listing(state["question"]) else 2)
            result = {"hits": len(evidence), "sources": [item.url for item in evidence]}
        except Exception as exc:
            evidence, result = [], {"error": str(exc) if isinstance(exc, (ValueError, PermissionError)) else type(exc).__name__}
        duration_ms = int((time.monotonic() - started) * 1000)
        self.knowledge.log_step(state["session_id"], "search_official_web", reason, duration_ms, result)
        return {"evidence": evidence, "action": result, "steps": [{"tool": "search_official_web", "reason": reason,
                                                                  "duration_ms": duration_ms, "result": result}]}

    def _refresh(self, state):
        state.get("progress", lambda *_: None)("web", "승인된 공식 페이지를 다시 수집하고 색인하고 있습니다")
        started = time.monotonic()
        reason = "Re-fetch and embed the explicitly requested approved official notice"
        url = URL.search(state["question"]).group(0)
        try:
            result = self.knowledge.refresh(url)
            direct = self.knowledge.by_url(url)
            evidence = [direct] if direct else []
        except Exception as exc:
            result, evidence = {"error": str(exc) if isinstance(exc, (ValueError, PermissionError)) else type(exc).__name__}, []
        duration_ms = int((time.monotonic() - started) * 1000)
        self.knowledge.log_step(state["session_id"], "refresh_official_page", reason, duration_ms, result)
        return {"evidence": evidence, "action": result, "steps": [{"tool": "refresh_official_page", "reason": reason,
                                                                  "duration_ms": duration_ms, "result": result}]}

    def _respond(self, state):
        question = state["question"]
        english = is_english(question)
        action = state.get("action", {})
        evidence = state.get("evidence", [])
        if "error" in action:
            answer = f"공식 공지 확인에 실패했습니다: {action['error']}" if not english else f"The official notice check failed: {action['error']}"
            return {"answer": answer, "usage": {}}
        if not evidence:
            answer = ("공식 사이트에서 답변에 사용할 공지를 찾지 못했습니다. 학교명을 포함해 다시 질문해 주세요."
                      if not english else "I could not find a usable official notice. Please include the university name.")
            return {"answer": answer, "usage": {}}
        started = time.monotonic()
        state.get("progress", lambda *_: None)("answer", "공식 웹 근거를 바탕으로 로컬 Qwen이 답변을 생성하고 있습니다")
        try:
            if state["mode"] == "discover" and brief_listing(question):
                answer, usage = self.model.answer_notice_list(question, evidence)
            else:
                answer, usage = self.model.answer(question, state.get("history", []), evidence)
            answer = localize_weekdays(answer, english)
            if not answer:
                raise ValueError("empty model answer")
            citations = [int(number) for number in re.findall(r"\[(\d+)\]", answer)]
            if not citations or any(number < 1 or number > len(evidence) for number in citations):
                answer = ("모델 답변의 공식 근거 인용을 확인하지 못했습니다. 아래 출처 원문을 확인해 주세요."
                          if not english else "I could not verify the model's source citation. Please check the official sources below.")
        except Exception as exc:
            answer = ("공식 공지를 찾았지만 로컬 모델 답변을 생성하지 못했습니다. 아래 원문을 확인해 주세요."
                      if not english else "I found official notices, but the local model could not generate an answer. Please check the sources below.")
            usage = {"error": type(exc).__name__}
        if state["mode"] == "refresh" and "action" in action:
            if action["action"] == "unchanged":
                prefix = ("공식 공지를 다시 확인했습니다. 변경이 없어 기존 벡터를 유지했습니다."
                          if not english else "I checked the official notice again. It has not changed, so the existing vectors remain valid.")
            else:
                prefix = (f"공식 공지 {action['action']}: 청크 {action['embedded_chunks']}개를 임베딩했습니다."
                          if not english else f"Official notice {action['action']}: embedded {action['embedded_chunks']} chunks.")
            answer = prefix + "\n\n" + answer
        duration_ms = int((time.monotonic() - started) * 1000)
        result = {"model": self.model.model_name, "prompt_version": getattr(self.model, "prompt_version", "unknown"), "usage": usage}
        self.knowledge.log_step(state["session_id"], "qwen_answer", "Answer from live official evidence", duration_ms, result)
        steps = [*state.get("steps", []), {"tool": "qwen_answer", "reason": "Answer from live official evidence",
                                            "duration_ms": duration_ms, "result": result}]
        return {"answer": answer, "steps": steps, "usage": usage}

    def run(self, question: str, session_id: str, history: list[dict[str, str]] | None = None,
            progress: Callable[[str, str], None] | None = None):
        state = self.graph.invoke({"question": question, "session_id": session_id, "history": history or [],
                                   "steps": [], "progress": progress or (lambda *_: None)})
        return {"answer": state["answer"], "sources": [item.json() for item in state.get("evidence", [])],
                "steps": state.get("steps", []), "usage": state.get("usage", {})}
