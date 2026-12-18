"""Chat transcript and per-turn agent trace."""

from uuid import uuid4
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from frontend.chat_job import ChatJob


EXAMPLES = [
    ("지원 자격", "UNIST 2027학년도 전기 1차 대학원 모집요강의 일반 지원 자격은?"),
    ("원서접수", "서울대 2027학년도 대학원 전기 원서접수 기간은 언제인가요?"),
    ("제출서류", "고대 대학원 2027학년도 전기 입학 시 필요한 원서는 무엇이 있어?"),
    ("영어성적", "UNIST 2027학년도 전기 1차 지원 시 토익은 필수인가요?"),
    ("최신 공지", "서울대 대학원 최신 입학 공지를 알려줘."),
    ("모집단위", "UNIST 2027학년도 전기 2차 석사과정을 모집하는 학과는?"),
    ("영어 질문", "What documents do I need for UNIST Spring 2027 first round?"),
    ("후속 질문", "그럼 2차는?"),
    ("대화 기억", "아까 내가 어느 학교에 대해 물었지?"),
]

_composer = st.components.v2.component(
    "question_composer",
    html=Path(__file__).with_name("composer.html").read_text(encoding="utf-8"),
    js=Path(__file__).with_name("composer.js").read_text(encoding="utf-8"),
)


def _start_question(question: str, replace_index: int | None = None) -> None:
    turns = st.session_state.turns
    prior = turns if replace_index is None else turns[:replace_index]
    history = []
    for turn in prior[-4:]:
        history.extend([{"role": "user", "content": turn["question"]},
                        {"role": "assistant", "content": turn["answer"]}])
    if replace_index is not None:
        # The previous answer must not leak back through backend session memory.
        st.session_state.session_id = str(uuid4())
    payload = {"question": question, "session_id": st.session_state.session_id, "history": history}
    st.session_state.chat_job = ChatJob(question, payload, replace_index)
    st.session_state.job_messages = []
    st.session_state.edit_draft = None


@st.fragment(run_every="1s")
def _pending_panel() -> None:
    job = st.session_state.get("chat_job")
    if job is None:
        return
    with st.chat_message("user"):
        st.write(job.question)
    if st.button("응답 중지 · 질문 수정", key="stop_chat_job"):
        job.cancel()
        st.session_state.chat_job = None
        st.session_state.edit_draft = job.question
        st.session_state.edit_index = job.replace_index
        st.session_state.session_id = str(uuid4())
        st.rerun()
    result = None
    error = None
    for event in job.poll():
        if event["event"] == "progress":
            st.session_state.job_messages.append(event["message"])
        elif event["event"] == "result":
            result = event["data"]
        elif event["event"] == "error":
            error = event["message"]
    if result is not None:
        turn = {"question": job.question, **result}
        if job.replace_index is None:
            st.session_state.turns.append(turn)
        else:
            st.session_state.turns[job.replace_index] = turn
        st.session_state.chat_job = None
        st.rerun()
    if error or job.finished.is_set():
        st.session_state.chat_job = None
        st.session_state.edit_draft = job.question
        st.session_state.edit_index = job.replace_index
        st.session_state.session_id = str(uuid4())
        st.session_state.chat_error = error or "응답이 완료되기 전에 연결이 종료됐습니다."
        st.rerun()
    with st.status("답변을 처리하고 있습니다...", expanded=True):
        for message in st.session_state.job_messages[-5:]:
            st.write(f"→ {message}")
        st.caption("이 화면에서 응답을 중지하고 질문을 수정할 수 있습니다.")


def render():
    st.title("자료 탐색")
    st.caption("공식 자료를 검색하고 답변의 출처와 처리 과정을 확인합니다.")
    if "session_id" not in st.session_state:
        st.session_state.session_id = str(uuid4())
    if "turns" not in st.session_state:
        st.session_state.turns = []
    if st.button("대화 초기화"):
        if st.session_state.get("chat_job"):
            st.session_state.chat_job.cancel()
            st.session_state.chat_job = None
        st.session_state.turns = []
        st.session_state.session_id = str(uuid4())
        st.session_state.edit_draft = None
        st.rerun()

    for index, turn in enumerate(st.session_state.turns):
        with st.chat_message("user"):
            st.write(turn["question"])
        with st.chat_message("assistant"):
            st.text(turn["answer"])
            if turn.get("worker"):
                worker_name = {"web": "공식 웹", "programs": "학위별 모집표", "rag": "자료 검색", "profile": "학교 기본 정보",
                               "reject": "범위 제한", "clarify": "질문 확인",
                               "recall": "최근 대화 확인"}.get(turn["worker"], turn["worker"])
                st.caption(f"담당 경로: {worker_name}" + (" · 반복 질문 캐시" if turn.get("cache_hit") else ""))
                flow = [step["tool"] for step in turn.get("steps", [])]
                if flow:
                    st.caption("호출 흐름: " + " → ".join(flow))
            if turn.get("response_language"):
                language_label = {"ko": "한국어", "en": "영어", "unsupported": "지원하지 않는 언어"}.get(
                    turn["response_language"], turn["response_language"])
                st.caption(f"선택된 답변 언어: {language_label} (질문 기준)")
            if turn.get("sources"):
                with st.expander(f"근거 {len(turn['sources'])}건"):
                    for i, source in enumerate(turn["sources"], 1):
                        link = source["url"] + (f"#page={source['page_number']}" if source.get("source_type") == "pdf" and source.get("page_number") else "")
                        method = source.get("retrieval_method")
                        score_label = ("공식 신입학 제출서류 표 · 최대 1시간 캐시" if method == "official_checklist" else
                                       "모집요강 제출서류 표 · 원본 해시 확인" if method == "pdf_checklist" else
                                       "공식 교수진 · 연구실" if method in {"search_faculty", "search_labs"} else
                                       "학위별 모집표" if method == "degree_table" else
                                       "학교 공식 자료 · 검토일 " + source["collected_at"] if method == "university_profile" else
                                       "모집 일정 직접 확인" if method == "verified_date_lookup" else
                                       "실시간 공식 웹" if source.get("source_type") == "live_html" else
                                       f"교차 인코더 {source['score']:.3f}" if method == "hybrid_cross_encoder" else
                                       f"하이브리드 RRF {source['score']:.4f}" if method == "hybrid_rrf" else
                                       f"유사도 {source['score']:.3f}")
                        st.link_button(f"[{i}] {source['title']}", link)
                        st.caption(score_label)
                        if source.get("context_indices"):
                            indices = ", ".join(map(str, source["context_indices"]))
                            st.caption(f"검색 중심 청크 {source['chunk_index']} · 사용 청크 {indices}")
                            for page in source.get("context_pages", []):
                                if page != source.get("page_number"):
                                    st.link_button(f"인접 근거 p.{page}", source["url"].split("#")[0] + f"#page={page}")
                        if method in {"hybrid_cross_encoder", "hybrid_rrf"}:
                            st.caption(f"벡터 {source.get('vector_score') or 0:.3f} · 키워드 {source.get('lexical_score') or 0:.3f} · RRF {source.get('rrf_score') or 0:.4f}")
                            if source.get("ranking_bonus"):
                                st.caption(f"일반 지원 자격 절 우선 +{source['ranking_bonus']:.2f}")
                        st.caption(f"게시 {source.get('published_at') or '미상'} · 수집 {source.get('collected_at') or '미상'} · {source.get('source_type', 'html').upper()}" + (f" p.{source['page_number']}" if source.get("page_number") else ""))
                        excerpt = source.get("prompt_excerpt")
                        if excerpt:
                            st.caption("답변 생성에 전달된 근거")
                            st.text(excerpt)
                        if not excerpt or excerpt != source["snippet"]:
                            st.caption("검색 청크 전문")
                            st.text(source["snippet"])
            with st.expander("내부 동작 · 도구와 지연"):
                for step in turn.get("steps", []):
                    st.markdown(f"**{step['tool']}** · {step['duration_ms']} ms")
                    st.caption(step["reason"])
                    result = step["result"]
                    if isinstance(result, (dict, list)):
                        st.json(result, expanded=False)
                    else:
                        st.code(str(result))
                usage = turn.get("usage", {})
                if usage:
                    st.caption(f"입력 토큰 {usage.get('prompt_eval_count', 0)} · 출력 토큰 {usage.get('eval_count', 0)}")
            if index == len(st.session_state.turns) - 1 and not st.session_state.get("chat_job"):
                if st.button("이 질문 수정 · 다시 보내기", key=f"edit_turn_{index}"):
                    st.session_state.edit_draft = turn["question"]
                    st.session_state.edit_index = index
                    st.rerun()

    if st.session_state.get("chat_job"):
        _pending_panel()
        return
    if st.session_state.get("chat_error"):
        st.error(st.session_state.pop("chat_error"))
    if st.session_state.get("edit_draft") is not None:
        with st.form("edit_question_form"):
            revised = st.text_area("질문 수정", value=st.session_state.edit_draft, height=90)
            submitted = st.form_submit_button("수정해서 다시 보내기", type="primary")
        if submitted and revised.strip():
            _start_question(revised.strip(), st.session_state.get("edit_index"))
            st.rerun()
        if st.button("수정 취소"):
            st.session_state.edit_draft = None
            st.rerun()
        return

    suggested_question = None
    today = datetime.now(ZoneInfo("Asia/Seoul"))
    admission_year = today.year + (today.month >= 7)
    if not st.session_state.turns and admission_year == 2027:
        st.caption("자주 묻는 2027학년도 질문")
        suggestions = [
            ("서울대 전기 원서접수", "서울대 2027학년도 대학원 전기 원서접수 기간은 언제인가요?"),
            ("UNIST 1차 지원 자격", "UNIST 2027학년도 전기 1차 대학원 모집요강의 일반 지원 자격은?"),
            ("UNIST 2차 원서접수", "UNIST 2027학년도 전기 2차 대학원 원서접수는 언제 시작하고 마감하나요?"),
        ]
        for column, (label, value) in zip(st.columns(3), suggestions):
            if column.button(label, use_container_width=True):
                suggested_question = value
    with st.bottom:
        draft = _composer(data=EXAMPLES, key="question_" + st.session_state.session_id,
                          on_submit_change=lambda: None)
    question = draft.submit or suggested_question
    if question:
        _start_question(question)
        st.rerun()
