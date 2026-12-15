"""Thin Streamlit shell; operational data and mutations go through FastAPI."""

import streamlit as st

from frontend.api_client import get
from frontend.pages import chat, crawl, database, prompts


st.set_page_config(page_title="대학원 입시 도우미", page_icon="🎓", layout="wide")

PAGES = {"채팅": chat.render, "크롤링": crawl.render,
         "DB 시각화": database.render, "프롬프트 평가": prompts.render}

with st.sidebar:
    st.title("대학원 입시 도우미")
    page = st.radio("화면", list(PAGES), label_visibility="collapsed")
    try:
        status = get("/status", timeout=8)
        st.divider()
        st.metric("문서", sum(status["documents"].values()))
        st.metric("임베딩 청크", f"{status['embedded_chunks']}/{status['chunks']}")
        st.caption(f"{status['generation_model']} · 프롬프트 {status['prompt_version']}")
        st.caption(status.get("retrieval", "pgvector"))
        st.caption(f"reranker: {status.get('reranker_status', 'unknown')}")
        st.caption(status["runtime"])
    except Exception as exc:
        st.error(f"백엔드 연결 오류: {exc}")

PAGES[page]()
