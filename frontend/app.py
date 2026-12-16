"""Thin Streamlit shell; operational data and mutations go through FastAPI."""

import json

import streamlit as st

from frontend.api_client import get
from frontend.views import chat, crawl, database, prompts


st.set_page_config(page_title="대학원 입시 도우미", page_icon="🎓", layout="wide")

PAGES = {"chat": chat.render, "crawl": crawl.render,
         "database": database.render, "prompts": prompts.render}
st.session_state.setdefault("active_page", "chat")
st.session_state.setdefault("turns", [])

with st.sidebar:
    st.title("대학원 입시 도우미")
    if st.button("🎓 입시 상담", key="nav_chat", use_container_width=True,
                 type="primary" if st.session_state.active_page == "chat" else "secondary"):
        st.session_state.active_page = "chat"

    with st.expander("운영 · 평가 도구"):
        for key, label in (("crawl", "공지 수집"), ("database", "문서·DB 확인"),
                           ("prompts", "프롬프트 평가")):
            if st.button(label, key=f"nav_{key}", use_container_width=True,
                         type="primary" if st.session_state.active_page == key else "secondary"):
                st.session_state.active_page = key

    with st.expander("시스템 상태"):
        try:
            status = get("/status", timeout=8)
            st.metric("문서", sum(status["documents"].values()))
            st.metric("임베딩 청크", f"{status['embedded_chunks']}/{status['chunks']}")
            st.caption(f"{status['generation_model']} · 프롬프트 {status['prompt_version']}")
            st.caption(status.get("retrieval", "pgvector"))
            st.caption(f"reranker: {status.get('reranker_status', 'unknown')}")
            st.caption(status["runtime"])
        except Exception as exc:
            st.error(f"백엔드 연결 오류: {exc}")

    with st.expander(f"현재 대화 이력 · {len(st.session_state.turns)}건"):
        if not st.session_state.turns:
            st.caption("아직 질문이 없습니다.")
        for number, turn in enumerate(st.session_state.turns, 1):
            st.caption(f"{number}. {turn['question'][:90]}")
        if st.session_state.turns:
            st.download_button("대화 이력 JSON 저장", data=json.dumps(st.session_state.turns, ensure_ascii=False, indent=2),
                               file_name="admissions-chat-history.json", mime="application/json",
                               use_container_width=True)

PAGES[st.session_state.active_page]()
