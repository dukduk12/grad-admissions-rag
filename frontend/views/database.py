"""Inspect document metadata, chunks, and embedding completeness."""

import requests
import streamlit as st

from frontend.api_client import get


def render():
    st.title("DB 시각화")
    st.caption("PostgreSQL 문서·청크·임베딩 상태를 읽기 전용으로 확인합니다.")
    try:
        overview = get("/ops/database/overview")
        left, right = st.columns(2)
        with left:
            st.subheader("사이트별 문서")
            st.bar_chart(overview["by_source"], x="source", y="documents")
        with right:
            st.subheader("사이트별 청크")
            st.bar_chart(overview["by_source"], x="source", y=["chunks", "embedded_chunks"])
        st.caption("임베딩 청크 수가 전체 청크 수와 같으면 색인이 완료된 상태입니다.")
    except requests.RequestException as exc:
        st.error(f"DB 요약 조회 실패: {exc}")
        return
    source = st.selectbox("사이트", ["전체", "snu", "korea", "unist"])
    source_type = st.selectbox("형식", ["전체", "html", "pdf"])
    page = st.number_input("페이지", min_value=1, value=1)
    params = {"limit": 50, "offset": (int(page) - 1) * 50}
    if source != "전체":
        params["source"] = source
    if source_type != "전체":
        params["source_type"] = source_type
    try:
        data = get("/ops/documents", params=params)
    except requests.RequestException as exc:
        st.error(f"DB 조회 실패: {exc}")
        return
    st.metric("필터 결과", data["total"])
    items = data["items"]
    if not items:
        st.info("해당 문서가 없습니다.")
        return
    st.dataframe([{"ID": item["id"], "사이트": item["source"], "형식": item["source_type"],
                   "제목": item["title"], "학년도": item["academic_year"],
                   "청크": item["chunks"], "임베딩": item["embedded_chunks"],
                   "수집 시각": item["collected_at"]} for item in items],
                 width="stretch", hide_index=True)
    choices = {f"{item['id']} · {item['title'][:90]}": item["id"] for item in items}
    selected = st.selectbox("문서 상세", list(choices))
    try:
        detail = get(f"/ops/documents/{choices[selected]}")
    except requests.RequestException as exc:
        st.error(f"문서 상세 조회 실패: {exc}")
        return
    st.link_button("공식 원문 열기", detail["url"])
    st.caption(f"{detail['source']} · {detail['source_type'].upper()} · {detail.get('entry_term') or '학기 미상'} · {detail['characters']}자")
    st.caption(f"게시 {detail.get('published_at') or '미상'} · 수집 {detail['collected_at']} · 갱신 {detail['updated_at']}")
    for chunk in detail["chunks"]:
        with st.expander(f"청크 {chunk['index']} · {'임베딩 완료' if chunk['embedded'] else '임베딩 대기'}" +
                         (f" · PDF p.{chunk['page_number']}" if chunk['page_number'] else "")):
            st.caption(f"{chunk['characters']}자")
            st.text(chunk["text"])
