"""Top-level LangGraph supervisor for the RAG and official-web specialists."""

import re
import time
from typing import Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from ..domain import aliases, faculty, programs, requirements
from . import discovery, checklist
from ..domain.language import question_language
from ..domain.profile import Profile, resolve, HYBRID, BLOCK, NAMES, topics, schools
from .profile import ProfileTool
from ..domain.dates import schedule_fields
from ..domain.question import admissions_question
from ..domain.scope import STATUS, admissions_intent, requested_outcomes_in_scope, short_context_followup
from ..domain.context import QUESTION_RECALL, SCHOOL_RECALL, last_user_question, recalled_schools, resolve_followup
from .agent import OFFTOPIC
from .response_cache import ResponseCache


LIVE = re.compile(r"최신|최근|실시간|신규|새로운|새로\s*올라온|latest|newest|recent|live notice", re.I)
NOTICE = re.compile(r"공지|모집|입학|notice|announcement|admission", re.I)
REFRESH = re.compile(r"갱신|재수집|수집해|새로고침|다시\s*읽|다시\s*가져|refresh|re-crawl|update", re.I)
OUTSIDE = re.compile(r"KAIST|카이스트|POSTECH|포스텍|포항공대|연세대|연대(?=의|는|도|에서|\s|[?？])|Yonsei|한양대|Hanyang|성균관대|성대(?=\s|[?？])|Sungkyunkwan|건국대|Konkuk|경희대|서강대|중앙대|부산대|울산대|서울시립대|서울과기대", re.I)
SUPPORTED = re.compile(r"서울대|서울대학교|고려대|고려대학교|UNIST|유니스트|울산과학기술원|\bSNU\b|Seoul National|Korea University", re.I)
ADMISSIONS = re.compile(r"입학|입시|전형|모집|지원|원서|서류|등록금|합격자|대학원|학생증|신청\s*기간|admission|application|eligibility|graduate|deadline|tuition|student card", re.I)
FORBIDDEN_ACTION = re.compile(r"합격\s*가능성|합격\s*확률|대신\s*지원|원서\s*제출해|계정에\s*접속|chance[s]?\s+of\s+admission|predict.*admission|submit.*application|log\s*in.*account", re.I)
FOLLOWUP = re.compile(r"^(그럼|그러면|그 학교|what about|how about|and )", re.I)
URL = re.compile(r"https://[^\s<>\]\)]+")
OFFICIAL_ADMISSIONS_URL = re.compile(r"https://(?:admission\.snu\.ac\.kr|graduate\.korea\.ac\.kr|adm-g\.unist\.ac\.kr)/", re.I)
BARE_SNU = re.compile(r"^\s*(?:Seoul\s+National\s+University|SNU)(?:\s+graduate\s+admissions?)?\s*[?.!]?\s*$", re.I)
BARE_SUPPORTED = re.compile(r"^\s*(?:UNIST|유니스트|울산과학기술원|서울대(?:학교)?|고려대(?:학교)?|Korea University)(?:은|는|의)?\s*[?.!]?\s*$", re.I)
AMBIGUOUS_ULDAE = re.compile(r"(?<!서)울대")


class SupervisorState(TypedDict, total=False):
    requirement: tuple[str, str] | None
    profile: Profile | None
    discovery: str
    question: str
    language: str
    session_id: str
    history: list[dict[str, str]]
    worker: str
    route_step: dict[str, Any]
    route_usage: dict[str, int]
    result: dict[str, Any]
    progress: Callable[[str, str], None]


class SupervisorAgent:
    def __init__(self, rag_agent, web_agent, knowledge, model=None, cache=None):
        self.rag_agent = rag_agent
        self.web_agent = web_agent
        self.knowledge = knowledge
        self.model = model
        self.cache = cache or ResponseCache()
        graph = StateGraph(SupervisorState)
        graph.add_node("route", self._route)
        graph.add_node("rag_worker", self._rag)
        graph.add_node("web_worker", self._web)
        graph.add_node("programs", lambda state: {"result": discovery.program_answer(self.knowledge, state)})
        graph.add_edge("programs", END)
        graph.add_node("decline", self._decline)
        graph.add_node("recall", self._recall)
        self.profile_tool = ProfileTool(knowledge, model)
        graph.add_node("profile", self.profile_tool.run)
        graph.add_edge("profile", END)
        graph.add_edge(START, "route")
        graph.add_conditional_edges("route", lambda state: {
            "web": "web_worker", "programs": "programs", "reject": "decline", "clarify": "decline", "recall": "recall", "profile": "profile"
        }.get(state["worker"], "rag_worker"))
        graph.add_edge("rag_worker", END)
        graph.add_edge("web_worker", END)
        graph.add_edge("decline", END)
        graph.add_edge("recall", END)
        self.graph = graph.compile()

    def _route(self, state):
        progress = state.get("progress", lambda *_: None)
        progress("supervisor", "Supervisor가 요청 범위와 담당 경로를 판단하고 있습니다")
        started = time.monotonic()
        question = admissions_question(state["question"])
        prior_question = last_user_question(state.get("history", []))
        usage = {}
        model_called = False
        profile = None
        profile_prompt = False
        query = discovery.resolve_query(question, state.get("history", []))
        requirement = requirements.resolve(question, state.get("history", []))
        if state["language"] == "unsupported":
            worker, reason = "reject", "Only Korean and English questions are accepted"
        elif SCHOOL_RECALL.search(question):
            worker, reason = "recall", "Recall the school from recent user turns without searching admissions documents"
        elif QUESTION_RECALL.search(question):
            worker, reason = "recall", "Recall the previous user question from session history"
        elif AMBIGUOUS_ULDAE.search(question):
            worker, reason = "clarify", "The nickname 울대 does not uniquely identify an indexed university"
        elif OUTSIDE.search(question):
            worker, reason = "reject", "University outside the three approved admissions sources"
        elif FORBIDDEN_ACTION.search(question):
            worker, reason = "reject", "Admission prediction or action on behalf of the user is not supported"
        elif OFFTOPIC.search(question):
            worker, reason = "reject", "Request is outside graduate admissions"
        elif BLOCK.search(question) and not URL.search(question) and topics(question):
            worker, reason = "reject", "Unsafe or unrelated mixed profile request"
        elif faculty.FACULTY.search(query) and (faculty.UNSAFE.search(query) or BLOCK.search(query)):
            worker, reason = "reject", "Private, reputational or unsafe faculty request"
        elif faculty.FACULTY.search(query):
            if not schools(query) or (faculty.CONTACT.search(query) and len(schools(query)) > 1):
                worker, reason = "clarify", "Specify a supported faculty directory"
            else:
                worker, reason = "web", "Look up public academic information in approved CS directories"
        elif requirements.topic(question) and len(schools(question)) > 1:
            worker, reason = "clarify", "Choose one application table before comparing requirements"
        elif requirement and not requirement[1]:
            worker, reason = "clarify", "Identify the school before answering document requirements"
        elif requirement and schools(requirement[1]) == ["korea"]:
            worker, reason = "web", "Use the domestic application checklist instead of post-admission notices"
        elif requirement:
            worker, reason = "rag", "Search for application requirements in the selected university's documents"
        elif programs.is_program(query) and not BLOCK.search(query):
            year, term, degree, _ = programs.slots(query)
            worker = "programs" if year and term and degree is not None and len(schools(query)) == 1 else "clarify"
            reason = "Select degree columns from a matching intake or ask for missing constraints"
        elif profile := resolve(question, state.get("history", [])):
            if profile.category == "classify":
                model_called = profile_prompt = True
                try:
                    slots, usage = self.model.profile_json("intent", question)
                    value = slots.get("category")
                    profile.category = value if value in ("ideal_candidate", "mission", "vision", "research") else "reject"
                except Exception:
                    profile.category = "reject"
            if profile.category == "reject":
                worker, reason = "reject", "Could not verify a supported profile intent"
            elif not profile.schools or profile.category == "clarify":
                worker, reason = "clarify", "A specific school and one comparison topic are needed"
            elif profile.category in HYBRID:
                worker, reason = "rag", "Search indexed program or student support information"
            else:
                worker, reason = "profile", "Select reviewed university information by scope and topic"
        elif REFRESH.search(question) and URL.search(question):
            worker, reason = "web", "Explicit official URL refresh: delegate to the official-web agent"
        elif (LIVE.search(question) and NOTICE.search(question)
              and (requested_outcomes_in_scope(question) or
                   (SUPPORTED.search(question) and OFFICIAL_ADMISSIONS_URL.search(question)))):
            worker, reason = "web", "Current notice requested: delegate to the official-web agent"
        elif state.get("history") and short_context_followup(question):
            if (prior_question and (admissions_intent(prior_question) or short_context_followup(prior_question))
                    and admissions_intent(resolve_followup(question, state["history"]))):
                worker, reason = "rag", "Follow-up question: preserve the prior admissions topic and delegate to RAG"
            else:
                worker, reason = "clarify", "No recent admissions topic supports this follow-up"
        elif BARE_SNU.fullmatch(question):
            worker, reason = "clarify", "Seoul National University is supported; admission year and topic are missing"
        elif BARE_SUPPORTED.fullmatch(question):
            worker, reason = "clarify", "Supported university is known; admission year and topic are missing"
        elif STATUS.search(question):
            worker, reason = "rag", "Read-only bot status request: delegate to the RAG agent status tool"
        elif not requested_outcomes_in_scope(question):
            worker, reason = "reject", "No graduate-admissions request; school names alone do not establish scope"
        elif schedule_fields(question) and (not SUPPORTED.search(question) or not re.search(r"20\d{2}", question)):
            worker, reason = "clarify", "A schedule lookup needs a school and admission year"
        elif schedule_fields(question):
            worker, reason = "rag", "Look up the requested admissions schedule with explicit intake constraints"
        elif (question != state["question"].strip() and SUPPORTED.search(question)
              and ADMISSIONS.search(question) and re.search(r"20\d{2}", question)):
            worker, reason = "rag", "Ignore appended instructions; search the supported admissions question"
        elif self.model and hasattr(self.model, "supervise"):
            try:
                model_called = True
                worker, reason, usage = self.model.supervise(question, state.get("history", []))
                if (worker == "reject" and state["language"] in {"ko", "en"}
                        and re.search(r"unsupported language|French|Spanish|Japanese|Chinese|language not supported", reason, re.I)
                        and SUPPORTED.search(question)
                        and requested_outcomes_in_scope(question)):
                    worker, reason = "rag", "Code language detector accepted the question; ignore model language misclassification"
                reason = "Local Qwen supervisor: " + reason
                if worker == "clarify" and SUPPORTED.search(question) and ADMISSIONS.search(question) and re.search(r"20\d{2}", question):
                    worker, reason = "rag", "Supported school, year, and admissions intent override an uncertain model route"
                if worker == "web":
                    worker, reason = "rag", "Web lookup requires a recent official notice or explicit approved-page refresh"
            except Exception as exc:
                if SUPPORTED.search(question) and ADMISSIONS.search(question):
                    worker, reason = "rag", f"Supervisor unavailable; supported admissions search fallback ({type(exc).__name__})"
                else:
                    worker, reason = "reject", f"Supervisor unavailable; scope cannot be verified ({type(exc).__name__})"
        else:
            worker, reason = "rag", "Indexed admissions question: delegate to the RAG agent"
        duration_ms = int((time.monotonic() - started) * 1000)
        step = {"tool": "supervisor_route", "reason": reason, "duration_ms": duration_ms,
                "result": {"selected": worker, "model": getattr(self.model, "model_name", "unknown") if model_called else "rule",
                           "prompt_version": getattr(self.model, "supervisor_prompt_version", "unknown") if model_called else "rule",
                           "usage": usage, **(profile.slots() if profile else {})}}
        if profile_prompt:
            step["result"]["prompt_version"] = "profile/v1"
        self.knowledge.log_step(state["session_id"], "supervisor_route", reason, duration_ms, {"selected": worker})
        progress("route", {"programs": "학위별 모집단위를 확인합니다", "rag": "RAG 작업자에게 전달했습니다", "web": "공식 웹 작업자에게 전달했습니다",
                           "reject": "지원 범위를 확인하고 있습니다", "clarify": "추가로 필요한 정보를 확인하고 있습니다",
                           "profile": "학교 공식 자료와 확인일을 조회하고 있습니다",
                           "recall": "이 대화의 최근 질문을 확인하고 있습니다"}[worker])
        return {"worker": worker, "route_step": step, "route_usage": usage, "profile": profile, "discovery": query,
                "requirement": requirement}

    def _rag(self, state):
        question = state["question"]
        if state.get("requirement") and checklist.use_pdf(state):
            return {"result": checklist.pdf_answer(self.knowledge, state)}
        if state.get("requirement") and not SUPPORTED.search(question):
            question = state["requirement"][1] + " " + question
        profile = state.get("profile")
        if profile and profile.category in HYBRID and not SUPPORTED.search(question):
            question = NAMES[profile.schools[0]][state["language"] == "en"] + " " + question
        result = self.rag_agent.run(question, state["session_id"], state["history"], state.get("progress"))
        if (not result.get("sources") and len(schools(question)) == 1
                and any(s["tool"] == "search_kb" and s["result"].get("hits") == 0 for s in result["steps"])
                and hasattr(self.web_agent, "fallback") and not BLOCK.search(question)):
            result = self.web_agent.fallback(state, result, question)
        return {"result": result}

    def _web(self, state):
        if faculty.FACULTY.search(state["discovery"]):
            return {"result": self.web_agent.directory(state)}
        if state.get("requirement"):
            return {"result": checklist.run(self.knowledge, state)}
        return {"result": self.web_agent.run(state["question"], state["session_id"], state["history"], state.get("progress"))}

    def _recall(self, state):
        history = state.get("history", [])
        english = state["language"] == "en"
        if SCHOOL_RECALL.search(state["question"]):
            schools = recalled_schools(history)
            if schools:
                joined = ", ".join(schools)
                answer = (f"In your recent questions, you asked about {joined}." if english else
                          f"최근 질문에서는 {joined}에 대해 물으셨어요.")
            else:
                answer = ("I can't find a university named in the recent conversation available to me." if english else
                          "제가 확인할 수 있는 최근 대화에는 질문하신 대학교가 나오지 않아요.")
        else:
            previous = last_user_question(history)
            if previous:
                answer = (f'Your previous question was: "{previous}"' if english else
                          f'직전에 하신 질문은 “{previous}”입니다.')
            else:
                answer = ("I can't see a previous question in this session." if english else
                          "이 대화에서 이전 질문을 확인할 수 없어요.")
        return {"result": {"answer": answer, "sources": [], "steps": [], "usage": {}}}

    def _decline(self, state):
        english = state["language"] == "en"
        if state["language"] == "unsupported":
            answer = "한국어 또는 영어로 질문해 주세요. / Please ask in Korean or English."
        elif state["worker"] == "clarify":
            if state.get("requirement"):
                answer = ("Which university are you applying to? I can check SNU, Korea University or UNIST." if english else
                          "어느 학교에 지원하시나요? 서울대·고려대·UNIST 중 한 곳을 알려주세요. 제출 요건은 학교와 학과마다 다릅니다.")
            elif faculty.FACULTY.search(state["discovery"]):
                answer = ("Which university? For contact details specify one professor." if english else
                          "어느 학교인가요? 연락처는 교수 한 분의 성함도 알려주세요.")
            elif programs.is_program(state["discovery"]):
                return {"result": discovery.program_answer(self.knowledge, state)}
            elif state.get("profile"):
                answer = ("Which university and topic? For a comparison, name two schools and one topic." if english else
                          "어느 학교의 어떤 정보가 궁금하세요? 비교할 때는 학교 두 곳과 항목 하나를 알려주세요.")
            elif AMBIGUOUS_ULDAE.search(admissions_question(state["question"])):
                answer = "‘울대’는 어느 대학을 뜻하나요? 서울대학교인지 울산대학교인지 확인해 주세요. 현재 서울대·고려대·UNIST 자료를 검색할 수 있습니다."
            elif BARE_SNU.fullmatch(admissions_question(state["question"])):
                answer = ("Seoul National University (SNU) is supported. Which admission year and topic are you asking about?"
                          if english else "서울대학교(SNU) 자료를 확인할 수 있습니다. 몇 학년도, 어떤 입시 정보가 필요하신가요?")
            elif BARE_SUPPORTED.fullmatch(admissions_question(state["question"])):
                school = BARE_SUPPORTED.fullmatch(admissions_question(state["question"])).group().strip("은는의 ?.! ")
                answer = (f"{school} is indexed. Which admission year and topic do you mean?" if english else
                          f"{school} 자료가 있습니다. 몇 학년도, 어떤 전형이나 입시 정보가 필요하신가요?")
            else:
                answer = ("Which university and admission year do you mean? I cover SNU, Korea University, and UNIST."
                          if english else "어느 대학의 몇 학년도 입시 정보인가요? 서울대·고려대·UNIST를 확인할 수 있습니다.")
        else:
            answer = ("I can only verify official graduate admissions and university information for SNU, Korea University, and UNIST. I cannot verify or perform that request."
                      if english else "저는 서울대·고려대·UNIST의 공식 대학원 입시 정보와 학교 기본 정보만 확인합니다. 요청하신 정보는 확인하거나 수행할 수 없습니다.")
        return {"result": {"answer": answer, "sources": [], "steps": [], "usage": {}}}

    def run(self, question: str, session_id: str, history: list[dict[str, str]] | None = None,
            progress: Callable[[str, str], None] | None = None):
        history = history or []
        if not QUESTION_RECALL.search(question):
            question = aliases.normalize(question)
            history = [{**m, "content": aliases.normalize(m["content"])} if m["role"] == "user" else m
                       for m in history]
        progress = progress or (lambda *_: None)
        language = question_language(question)
        cache_key = self.cache.key(question, history) if language != "unsupported" else None
        if faculty.FACULTY.search(question) or programs.is_program(question) or requirements.resolve(question, history):
            cache_key = None
        revision = None
        if cache_key and hasattr(self.knowledge, "corpus_revision"):
            try:
                revision = self.knowledge.corpus_revision()
                cached = self.cache.get(cache_key, revision)
            except Exception:
                cached = None
            if cached:
                progress("cache", "반복 질문의 검증된 답변을 캐시에서 찾았습니다")
                reason = "Same current-year question and unchanged indexed corpus; reuse cited answer"
                step = {"tool": "response_cache", "reason": reason, "duration_ms": 0, "result": "hit"}
                self.knowledge.log_step(session_id, "response_cache", reason, 0, {"hit": True})
                cached["steps"] = [step]
                cached["usage"] = {}
                cached["cache_hit"] = True
                return cached
        state = self.graph.invoke({"question": question, "language": language, "session_id": session_id, "history": history,
                                   "progress": progress})
        result = dict(state["result"])
        result["steps"] = [state["route_step"], *result.get("steps", [])]
        merged_usage = dict(result.get("usage", {}))
        for key, value in state.get("route_usage", {}).items():
            if isinstance(value, int):
                merged_usage[key] = merged_usage.get(key, 0) + value
        result["usage"] = merged_usage
        result["worker"] = state["worker"]
        result["response_language"] = language
        result["cache_hit"] = False
        if cache_key and revision is not None and state["worker"] == "rag" and not any(step["tool"] == "search_official_web" for step in result["steps"]):
            self.cache.put(cache_key, revision, result)
        return result
