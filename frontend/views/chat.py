"""Chat transcript and per-turn agent trace."""

from uuid import uuid4
from datetime import datetime
import time
from zoneinfo import ZoneInfo

import requests
import streamlit as st

from frontend.api_client import stream_chat


def render():
    st.title("대학원 입시 도우미")
    st.caption("서울대 · 고려대 · UNIST 공식 공지를 바탕으로 한국어·영어 질문에 답합니다. 답변의 출처와 내부 동작도 확인할 수 있습니다.")
    if "session_id" not in st.session_state:
        st.session_state.session_id = str(uuid4())
    if "turns" not in st.session_state:
        st.session_state.turns = []
    if st.button("대화 초기화"):
        st.session_state.turns = []
        st.session_state.session_id = str(uuid4())
        st.rerun()

    for turn in st.session_state.turns:
        with st.chat_message("user"):
            st.write(turn["question"])
        with st.chat_message("assistant"):
            st.text(turn["answer"])
            if turn.get("worker"):
                worker_name = {"web": "공식 웹", "rag": "하이브리드 RAG",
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
                        score_label = ("실시간 공식 웹" if source.get("source_type") == "live_html" else
                                       f"교차 인코더 {source['score']:.3f}" if method == "hybrid_cross_encoder" else
                                       f"하이브리드 RRF {source['score']:.4f}" if method == "hybrid_rrf" else
                                       f"유사도 {source['score']:.3f}")
                        st.link_button(f"[{i}] {source['title']}", link)
                        st.caption(score_label)
                        if method and source.get("source_type") != "live_html":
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
    question = st.chat_input("학교·학년도·전형을 넣어 질문해 보세요") or suggested_question
    if question:
        history = []
        for turn in st.session_state.turns[-4:]:
            history.extend([{"role": "user", "content": turn["question"]},
                            {"role": "assistant", "content": turn["answer"]}])
        with st.chat_message("user"):
            st.write(question)
        with st.status("Supervisor가 요청을 분류하고 있습니다...", expanded=True) as progress:
            started = time.monotonic()
            current_stage = "질문을 전달하고 있습니다"
            clock = st.empty()
            result = None
            try:
                for event in stream_chat({"question": question, "session_id": st.session_state.session_id,
                                          "history": history}):
                    if event["event"] == "progress":
                        current_stage = event["message"]
                        st.write(f"→ {current_stage}")
                    elif event["event"] == "result":
                        result = event["data"]
                    elif event["event"] == "error":
                        raise requests.RequestException(event["message"])
                    elapsed = int(time.monotonic() - started)
                    clock.caption(f"{elapsed}초 경과")
                    progress.update(label=f"{current_stage} · {elapsed}초")
                if result is None:
                    raise requests.RequestException("응답이 완료되기 전에 연결이 종료됐습니다.")
                st.session_state.turns.append({"question": question, **result})
                progress.update(label="답변 완료", state="complete", expanded=False)
            except requests.RequestException as exc:
                st.session_state.turns.append({"question": question,
                                               "answer": f"요청 실패: {exc}", "sources": [], "steps": []})
                progress.update(label="요청 실패", state="error", expanded=False)
        st.rerun()
