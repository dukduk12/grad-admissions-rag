"""Run bounded collection and inspect crawler evidence."""

import requests
import streamlit as st

from frontend.api_client import get, post


def render():
    st.title("크롤링")
    st.caption("공식 사이트의 공개 공지만 수집합니다. 배치 수집은 시연용 미색인 공지를 건너뜁니다.")
    st.info("월간 재수집 설정: 매월 1일 03:00 (Asia/Seoul). scheduler 컨테이너가 실행 중일 때 HTML 수집·임베딩과 승인 PDF 갱신을 수행합니다.")
    try:
        data = get("/ops/crawl")
    except requests.RequestException as exc:
        st.error(f"수집 상태를 읽지 못했습니다: {exc}")
        return

    status = data["status"]
    a, b, c = st.columns(3)
    a.metric("저장 문서", sum(status["documents"].values()))
    b.metric("임베딩", f"{status['embedded_chunks']}/{status['chunks']}")
    c.metric("수집 이벤트", sum(status["events"].values()))
    st.dataframe([{"사이트": item["name"], "도메인": item["domain"],
                   "문서": status["documents"].get(item["name"], 0),
                   "최대 목록 페이지": item["max_pages"]} for item in data["sources"]],
                 width="stretch", hide_index=True)

    st.subheader("배치 수집과 임베딩")
    with st.form("crawl_batch"):
        source = st.selectbox("사이트", ["all", "snu", "korea", "unist"])
        pages = st.number_input("목록 페이지 수", min_value=1, max_value=20, value=1)
        limit = st.number_input("사이트별 문서 상한", min_value=1, max_value=100, value=20)
        submitted = st.form_submit_button("수집 시작")
    if submitted:
        try:
            job = post("/ops/crawl/jobs", {"source": source, "pages": int(pages), "limit": int(limit)})
            st.session_state.crawl_job_id = job["id"]
            st.success(f"작업 시작: {job['id']}")
        except requests.RequestException as exc:
            st.error(f"작업을 시작하지 못했습니다: {exc}")
    job_id = st.session_state.get("crawl_job_id") or (data.get("latest_job") or {}).get("id")
    if job_id:
        try:
            job = get(f"/ops/crawl/jobs/{job_id}")
            st.write(f"작업 상태: **{job['state']}** · 시작 {job['started_at']}")
            if job.get("result"):
                st.json(job["result"], expanded=False)
            if job.get("error"):
                st.error(job["error"])
            if st.button("작업 상태 새로고침"):
                st.rerun()
        except requests.RequestException as exc:
            st.error(f"작업 상태 조회 실패: {exc}")

    with st.expander("승인된 한 페이지 갱신", expanded=False):
        st.caption("이미 저장된 공식 공지 또는 설정에 미리 승인한 시연 URL만 갱신할 수 있습니다.")
        url = st.text_input("공식 공지 URL")
        if st.button("이 URL 수집·임베딩", disabled=not url):
            with st.spinner("공식 페이지를 확인하고 임베딩하고 있습니다..."):
                try:
                    result = post("/ops/crawl/refresh", {"url": url}, timeout=300)
                    st.json(result["result"])
                except requests.RequestException as exc:
                    st.error(f"갱신 실패: {exc}")

    st.subheader("최근 수집 이벤트")
    st.dataframe(data["events"], width="stretch", hide_index=True)
    with st.expander("시연용 미색인 공지 상태"):
        for item in data["sources"]:
            for holdout in item["holdouts"]:
                st.write(f"{item['name']} · {'색인됨' if holdout['indexed'] else '미색인'} · {holdout['url']}")
