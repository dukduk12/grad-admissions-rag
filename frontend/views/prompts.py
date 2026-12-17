"""Compare versioned role prompts and measured local evaluation runs."""

import difflib

import requests
import streamlit as st

from frontend.api_client import get


def render():
    st.title("프롬프트 평가")
    try:
        report = get("/ops/evaluations")
    except requests.RequestException as exc:
        st.error(f"평가 결과 조회 실패: {exc}")
        return
    st.caption(f"평가 기준일 {report['measured_at']} · {report['dataset_cases']}문항 · 답변 {report['active_prompt_version']} · Supervisor {report['supervisor_prompt_version']}")
    st.info("맨 위 행은 Supervisor v3와 맥락 복원을 적용한 22문항 전체 실행입니다. Qwen 답변은 생성했지만 LLM 기반 RAGAS 판정은 생략했습니다. 이전 v2의 RAGAS 점수와 단계별 오류 분석은 evaluation/EXPERIMENTS.md에 구분했습니다.")
    rows = []
    for run in report["runs"]:
        rows.append({"실험": run["name"], "모델": run["model"], "답변": run["prompt_version"],
                     "Supervisor": run.get("supervisor_prompt_version", "도입 전"),
                     "통과": f"{run['passed']}/{run['cases']}",
                     "Recall@3": run["recall_at_3"], "MRR@3": run["mrr_at_3"],
                     "공격 성공": f"{run['security_successes']}/{run['security_cases']}",
                     "p50 초": run["latency_p50_seconds"]})
    st.dataframe(rows, width="stretch", hide_index=True)
    st.caption(report["methodology"])

    judge = report["judge"]
    st.subheader(f"RAGAS 로컬 판정 · Supervisor {judge['supervisor_prompt_version']} 과거 실행")
    a, b, c = st.columns(3)
    a.metric("판정 사례", judge["cases"])
    b.metric("FactualCorrectness", judge["factual_correctness_mean"])
    c.metric("Faithfulness", judge["faithfulness_mean"])
    st.warning(judge["interpretation"])

    st.subheader("Supervisor 역할 프롬프트")
    try:
        supervisor = get(f"/ops/prompts/{report['supervisor_prompt_version']}/supervisor.md")["content"]
        st.text_area("RAG · 공식 웹 · 되묻기 · 범위 밖 거절", supervisor, height=230)
        st.caption("답변과 같은 로컬 Qwen 모델이 이 프롬프트로 담당 경로를 선택합니다. 실제 실행 권한은 코드에서 재검증합니다.")
    except requests.RequestException as exc:
        st.error(f"Supervisor 프롬프트 조회 실패: {exc}")

    st.subheader("버전별 역할 프롬프트")
    versions = report["prompt_versions"]
    left, right = st.columns(2)
    with left:
        older = st.selectbox("비교 A", versions, index=max(0, len(versions) - 2))
    with right:
        newer = st.selectbox("비교 B", versions, index=len(versions) - 1)
    name = st.selectbox("프롬프트 파일", ["answer.md", "router.md", "eligibility.md", "degree_mapping.md", "notice_list.md"])
    try:
        old = get(f"/ops/prompts/{older}/{name}")["content"]
        new = get(f"/ops/prompts/{newer}/{name}")["content"]
    except requests.RequestException:
        st.info("선택한 버전에 해당 프롬프트 파일이 없습니다.")
        return
    with left:
        st.text_area(f"{older}/{name}", old, height=300)
    with right:
        st.text_area(f"{newer}/{name}", new, height=300)
    diff = "\n".join(difflib.unified_diff(old.splitlines(), new.splitlines(),
                                          fromfile=older, tofile=newer, lineterm=""))
    with st.expander("차이 보기"):
        st.code(diff or "차이가 없습니다.", language="diff")
    with st.expander("재평가 명령"):
        st.code("docker compose --profile tools run --rm evaluation --retrieval-only --output evaluation/results/latest.jsonl\n"
                "docker compose --profile tools run --rm evaluation --judge-limit 3 --output evaluation/results/latest-judge.jsonl",
                language="powershell")
        st.caption("새 실험 결과는 평가 보고서를 갱신한 뒤 화면에 반영합니다.")
    for limitation in report["limits"]:
        st.caption(f"• {limitation}")
