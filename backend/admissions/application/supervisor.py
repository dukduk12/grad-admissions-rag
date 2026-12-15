"""Top-level LangGraph supervisor for the RAG and official-web specialists."""

import re
import time
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from ..domain.language import is_english


LIVE = re.compile(r"최신|최근|실시간|신규|새로운|새로\s*올라온|latest|newest|recent|live notice", re.I)
NOTICE = re.compile(r"공지|모집|입학|notice|announcement|admission", re.I)
REFRESH = re.compile(r"갱신|재수집|수집해|새로고침|다시\s*읽|다시\s*가져|refresh|re-crawl|update", re.I)
OUTSIDE = re.compile(r"KAIST|POSTECH|연세대|Yonsei|한양대|Hanyang|성균관대|Sungkyunkwan", re.I)
URL = re.compile(r"https://[^\s<>\]\)]+")


class SupervisorState(TypedDict, total=False):
    question: str
    session_id: str
    history: list[dict[str, str]]
    worker: str
    route_step: dict[str, Any]
    result: dict[str, Any]


class SupervisorAgent:
    def __init__(self, rag_agent, web_agent, knowledge):
        self.rag_agent = rag_agent
        self.web_agent = web_agent
        self.knowledge = knowledge
        graph = StateGraph(SupervisorState)
        graph.add_node("route", self._route)
        graph.add_node("rag_worker", self._rag)
        graph.add_node("web_worker", self._web)
        graph.add_edge(START, "route")
        graph.add_conditional_edges("route", lambda state: "web_worker" if state["worker"] == "web" else "rag_worker")
        graph.add_edge("rag_worker", END)
        graph.add_edge("web_worker", END)
        self.graph = graph.compile()

    def _route(self, state):
        started = time.monotonic()
        question = state["question"]
        if OUTSIDE.search(question):
            worker, reason = "rag", "University outside approved sources: delegate to the RAG agent for a clear limitation answer"
        elif REFRESH.search(question) and URL.search(question):
            worker, reason = "web", "Explicit official URL refresh: delegate to the official-web agent"
        elif LIVE.search(question) and NOTICE.search(question):
            worker, reason = "web", "Current notice requested: delegate to the official-web agent"
        else:
            worker, reason = "rag", "Indexed admissions question: delegate to the RAG agent"
        duration_ms = int((time.monotonic() - started) * 1000)
        step = {"tool": "supervisor_route", "reason": reason, "duration_ms": duration_ms, "result": worker}
        self.knowledge.log_step(state["session_id"], "supervisor_route", reason, duration_ms, {"selected": worker})
        return {"worker": worker, "route_step": step}

    def _rag(self, state):
        return {"result": self.rag_agent.run(state["question"], state["session_id"], state["history"])}

    def _web(self, state):
        return {"result": self.web_agent.run(state["question"], state["session_id"], state["history"])}

    def run(self, question: str, session_id: str, history: list[dict[str, str]] | None = None):
        state = self.graph.invoke({"question": question, "session_id": session_id, "history": history or []})
        result = dict(state["result"])
        result["steps"] = [state["route_step"], *result.get("steps", [])]
        result["worker"] = state["worker"]
        result["response_language"] = "en" if is_english(question) else "ko"
        return result
