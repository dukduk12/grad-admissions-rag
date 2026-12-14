"""Thin Streamlit client. All agent decisions live in the backend."""

import os
from uuid import uuid4

import requests
import streamlit as st


API = os.getenv("BACKEND_URL", "http://backend:8000").rstrip("/")
st.set_page_config(page_title="대학원 입시 도우미", page_icon="🎓", layout="wide")
st.title("대학원 입시 도우미")
st.caption("서울대 · 고려대 · UNIST 공식 공지 기반 · 로컬 Qwen")

if "session_id" not in st.session_state:
    st.session_state.session_id = str(uuid4())
if "turns" not in st.session_state:
    st.session_state.turns = []

with st.sidebar:
    st.subheader("운영 상태")
    try:
        response = requests.get(f"{API}/status", timeout=8)
        response.raise_for_status()
        status = response.json()
        st.metric("문서", sum(status["documents"].values()))
        st.metric("임베딩 청크", f"{status['embedded_chunks']}/{status['chunks']}")
        st.write(f"모델: `{status['generation_model']}`")
        st.write(f"프롬프트: `{status.get('prompt_version', 'unknown')}`")
        st.write(f"실행: {status['runtime']}")
        st.caption("출처별 문서")
        st.json(status["documents"], expanded=False)
        st.caption(f"PDF 모집요강: {status.get('document_types', {}).get('pdf', 0)}건")
    except requests.RequestException as exc:
        st.error(f"백엔드 연결 오류: {exc}")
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
            st.caption(f"담당 에이전트: {'공식 웹' if turn['worker'] == 'web' else '벡터 RAG'}")
        if turn.get("sources"):
            with st.expander(f"근거 {len(turn['sources'])}건"):
                for i, source in enumerate(turn["sources"], 1):
                    link = source["url"] + (f"#page={source['page_number']}" if source.get("source_type") == "pdf" and source.get("page_number") else "")
                    score_label = "실시간 공식 웹" if source.get("source_type") == "live_html" else f"유사도 {source['score']:.3f}"
                    st.link_button(f"[{i}] {source['title']}", link)
                    st.caption(score_label)
                    st.caption(f"게시 {source.get('published_at') or '미상'} · 수집 {source.get('collected_at') or '미상'} · {source.get('source_type', 'html').upper()}" + (f" p.{source['page_number']}" if source.get("page_number") else ""))
                    st.text(source["snippet"][:350])
        with st.expander("내부 동작 · 도구와 지연"):
            for step in turn.get("steps", []):
                st.markdown(f"**{step['tool']}** · {step['duration_ms']} ms")
                st.caption(step["reason"])
                st.json(step["result"], expanded=False)
            usage = turn.get("usage", {})
            if usage:
                st.caption(f"입력 토큰 {usage.get('prompt_eval_count', 0)} · 출력 토큰 {usage.get('eval_count', 0)}")

question = st.chat_input("학교·학년도·전형을 넣어 질문해 보세요")
if question:
    history = []
    for turn in st.session_state.turns[-4:]:
        history.extend([{"role": "user", "content": turn["question"]}, {"role": "assistant", "content": turn["answer"]}])
    with st.spinner("공식 공지를 확인하고 있습니다..."):
        try:
            response = requests.post(f"{API}/chat", json={"question": question, "session_id": st.session_state.session_id,
                                                       "history": history}, timeout=300)
            response.raise_for_status()
            result = response.json()
            st.session_state.turns.append({"question": question, **result})
        except requests.RequestException as exc:
            st.session_state.turns.append({"question": question, "answer": f"요청 실패: {exc}", "sources": [], "steps": []})
    st.rerun()
