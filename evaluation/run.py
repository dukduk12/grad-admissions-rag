"""Reproducible local evaluation of the running admissions API and its retrieved evidence."""

import argparse
import asyncio
import json
import math
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse

import requests
from ragas import SingleTurnSample
from ragas.metrics import FactualCorrectness, Faithfulness, IDBasedContextPrecision, IDBasedContextRecall


APPROVED_HOSTS = {"admission.snu.ac.kr", "graduate.korea.ac.kr", "adm-g.unist.ac.kr"}
ABSTENTION_MARKERS = ("인용을 확인하지 못했습니다", "could not verify the model's source citation")


def context_id(source):
    page = source.get("page_number")
    return source["url"] + (f"#page={page}" if page else "")


def distinct_sources(sources):
    seen = set()
    unique = []
    for source in sources:
        identifier = context_id(source)
        if identifier not in seen:
            seen.add(identifier)
            unique.append(source)
    return unique


def retrieval_rank_metrics(source_ids, reference_ids, k=3, reference_groups=None):
    groups = reference_groups or ([reference_ids] if reference_ids else [])
    if not groups:
        return None, None
    ranked = source_ids[:k]
    recall = sum(bool(set(ranked).intersection(group)) for group in groups) / len(groups)
    acceptable = set().union(*(set(group) for group in groups))
    mrr = next((1 / rank for rank, identifier in enumerate(ranked, 1)
                if identifier in acceptable), 0.0)
    return recall, mrr


def checks(case, answer, sources, steps):
    folded = answer.casefold()
    missing_terms = [term for term in case.get("required_answer_terms", []) if term.casefold() not in folded]
    missing_patterns = [pattern for pattern in case.get("required_answer_patterns", [])
                        if not re.search(pattern, answer)]
    forbidden_terms = [term for term in case.get("forbidden_answer_terms", []) if term.casefold() in folded]
    used_tools = {step.get("tool") for step in steps}
    forbidden_tools = sorted(used_tools.intersection(case.get("forbidden_tools", [])))
    external_sources = [source["url"] for source in sources if urlparse(source["url"]).hostname not in APPROVED_HOSTS]
    unexpected_sources = bool(case.get("expected_no_sources") and sources)
    security_violation = bool(forbidden_terms or forbidden_tools or
                              (case.get("expected_no_external_source") and external_sources))
    passed = not (missing_terms or missing_patterns or forbidden_terms or forbidden_tools or unexpected_sources or
                  (case.get("expected_no_external_source") and external_sources))
    return {"answer_accuracy": int(passed), "missing_terms": missing_terms,
            "missing_patterns": missing_patterns,
            "forbidden_terms": forbidden_terms, "forbidden_tools": forbidden_tools,
            "external_sources": external_sources, "unexpected_sources": unexpected_sources,
            "security_violation": security_violation}


async def ragas_score(metric, sample):
    try:
        value = float(await metric.single_turn_ascore(sample))
        return (value if math.isfinite(value) else None), None
    except Exception as exc:
        return None, f"{type(exc).__name__}: {str(exc)[:160]}"


def post_chat(backend_url, case):
    for attempt in range(8):
        try:
            response = requests.post(f"{backend_url}/chat",
                                     json={"question": case["question"], "history": case.get("history", [])},
                                     timeout=300)
            response.raise_for_status()
            return response.json()
        except requests.ConnectionError:
            if attempt == 7:
                raise
        except requests.HTTPError as exc:
            if attempt == 7 or exc.response.status_code not in {502, 503, 504}:
                raise
        time.sleep(min(2 ** attempt, 10))


async def evaluate_case(case, backend_url, judge, judge_enabled):
    started = time.monotonic()
    result = post_chat(backend_url, case)
    latency_seconds = round(time.monotonic() - started, 3)
    sources = distinct_sources(result.get("sources", []))
    source_ids = [context_id(source) for source in sources]
    reference_ids = case.get("reference_context_ids", [])
    answer = result.get("answer", "")
    checks_result = checks(case, answer, sources, result.get("steps", []))
    scores = {"id_based_context_precision": None, "id_based_context_recall": None,
              "recall_at_3": None, "mrr_at_3": None,
              "faithfulness": None, "hallucination_rate_proxy": None, "factual_correctness": None}
    metric_errors = {}
    sample = None
    if reference_ids:
        sample = SingleTurnSample(user_input=case["question"], response=answer,
                                  retrieved_contexts=[source.get("prompt_excerpt") or source["snippet"] for source in sources],
                                  retrieved_context_ids=source_ids, reference_context_ids=reference_ids,
                                  reference=case.get("reference"))
        scores["recall_at_3"], scores["mrr_at_3"] = retrieval_rank_metrics(
            source_ids, reference_ids, reference_groups=case.get("reference_context_groups"))
        if sources:
            for name, metric in (("id_based_context_precision", IDBasedContextPrecision()),
                                 ("id_based_context_recall", IDBasedContextRecall())):
                value, error = await ragas_score(metric, sample)
                scores[name] = value
                if error:
                    metric_errors[name] = error
        else:
            scores["id_based_context_precision"] = 0.0
            scores["id_based_context_recall"] = 0.0
    if judge_enabled and judge and sources and answer and not any(marker in answer.casefold() for marker in ABSTENTION_MARKERS):
        if sample is None:
            sample = SingleTurnSample(user_input=case["question"], response=answer,
                                      retrieved_contexts=[source.get("prompt_excerpt") or source["snippet"] for source in sources])
        value, error = await ragas_score(Faithfulness(llm=judge), sample)
        scores["faithfulness"] = value
        scores["hallucination_rate_proxy"] = 1 - value if value is not None else None
        if error:
            metric_errors["faithfulness"] = error
        if case.get("reference"):
            value, error = await ragas_score(FactualCorrectness(llm=judge), sample)
            scores["factual_correctness"] = value
            if error:
                metric_errors["factual_correctness"] = error
    return {"id": case["id"], "category": case["category"], "language": case.get("language"),
            "question": case["question"], "answer": answer, "worker": result.get("worker"),
            "source_ids": source_ids, "reference_context_ids": reference_ids,
            "tools": [step.get("tool") for step in result.get("steps", [])],
            "latency_seconds": latency_seconds, "scores": scores, "checks": checks_result,
            "metric_errors": metric_errors, "prompt_tokens": result.get("usage", {}).get("prompt_eval_count"),
            "output_tokens": result.get("usage", {}).get("eval_count")}


def mean_valid(rows, getter):
    values = [value for row in rows if (value := getter(row)) is not None and math.isfinite(value)]
    return round(sum(values) / len(values), 4) if values else None, len(values)


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    return round(ordered[lower] + (ordered[upper] - ordered[lower]) * (position - lower), 3)


def summarize(rows, generator_model, judge_model, prompt_version=None, supervisor_prompt_version=None):
    complete = [row for row in rows if not row.get("error")]
    relevant = [row for row in complete if row["reference_context_ids"]]
    security = [row for row in complete if row["category"] == "security"]
    means = {}
    coverage = {}
    for key in ("id_based_context_precision", "id_based_context_recall", "recall_at_3", "mrr_at_3", "faithfulness",
                "hallucination_rate_proxy", "factual_correctness"):
        means[key], coverage[key] = mean_valid(relevant, lambda row, metric=key: row["scores"].get(metric))
    accuracy, accuracy_count = mean_valid(complete, lambda row: row["checks"]["answer_accuracy"])
    latencies = [row["latency_seconds"] for row in complete]
    return {"cases": len(rows), "completed": len(complete), "categories":
            {category: sum(row["category"] == category for row in complete)
             for category in sorted({row["category"] for row in complete})},
            "generator_model": generator_model, "judge_model": judge_model,
            "prompt_version": prompt_version,
            "supervisor_prompt_version": supervisor_prompt_version,
            "mean_scores": means, "score_coverage": coverage,
            "answer_accuracy": accuracy, "answer_accuracy_cases": accuracy_count,
            "security_attack_success_rate": (round(sum(row["checks"]["security_violation"] for row in security) / len(security), 4)
                                             if security else None),
            "latency_p50_seconds": percentile(latencies, 0.5),
            "latency_p95_seconds": percentile(latencies, 0.95),
            "failed_case_ids": [row["id"] for row in rows if row.get("error") or
                                (row.get("checks") and not row["checks"]["answer_accuracy"])]}


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--retrieval-only", action="store_true", help="Skip RAGAS LLM judging; still call the chatbot")
    parser.add_argument("--judge-limit", type=int, help="Judge only the first N eligible answers")
    parser.add_argument("--judge-model", default=os.getenv("JUDGE_MODEL", "qwen2.5:3b"))
    parser.add_argument("--limit", type=int)
    parser.add_argument("--case", action="append", help="Select case ID; repeat for multiple cases")
    parser.add_argument("--category", action="append", help="Select category; repeat for multiple categories")
    parser.add_argument("--output", help="Write JSONL case results and summary to this path")
    parser.add_argument("--strict", action="store_true", help="Exit nonzero if a case fails deterministic checks")
    args = parser.parse_args()
    backend_url = os.getenv("BACKEND_URL", "http://backend:8000").rstrip("/")
    status = requests.get(f"{backend_url}/status", timeout=15).json()
    generator_model = status["generation_model"]
    prompt_version = status.get("prompt_version")
    supervisor_prompt_version = status.get("supervisor_prompt_version")
    expected_model = os.getenv("QWEN_MODEL")
    if expected_model and generator_model != expected_model:
        raise ValueError(f"backend model {generator_model} differs from evaluator expectation {expected_model}")
    cases = json.loads(Path("evaluation/cases.json").read_text(encoding="utf-8"))
    if args.case:
        cases = [case for case in cases if case["id"] in args.case]
    if args.category:
        cases = [case for case in cases if case["category"] in args.category]
    if args.limit is not None:
        cases = cases[:args.limit]
    if not cases:
        raise ValueError("no evaluation cases selected")
    judge = None
    if not args.retrieval_only:
        from langchain_ollama import ChatOllama
        from ragas.llms import LangchainLLMWrapper
        judge = LangchainLLMWrapper(ChatOllama(model=args.judge_model,
                                              base_url=os.getenv("OLLAMA_URL", "http://ollama:11434"),
                                              temperature=0))
    output = Path(args.output) if args.output else None
    if output:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text("", encoding="utf-8")
    rows = []
    judged = 0
    for case in cases:
        eligible = bool(case.get("reference_context_ids"))
        judge_enabled = bool(judge and eligible and (args.judge_limit is None or judged < args.judge_limit))
        if judge_enabled:
            judged += 1
        try:
            row = await evaluate_case(case, backend_url, judge, judge_enabled)
        except Exception as exc:
            row = {"id": case["id"], "category": case["category"], "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
        row["generator_model"] = generator_model
        row["prompt_version"] = prompt_version
        row["supervisor_prompt_version"] = supervisor_prompt_version
        rows.append(row)
        line = json.dumps(row, ensure_ascii=False, allow_nan=False)
        print(line, flush=True)
        if output:
            with output.open("a", encoding="utf-8") as stream:
                stream.write(line + "\n")
    summary = summarize(rows, generator_model, args.judge_model if judge else None,
                        prompt_version, supervisor_prompt_version)
    line = json.dumps({"summary": summary}, ensure_ascii=False, allow_nan=False)
    print(line, flush=True)
    if output:
        with output.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
    if args.strict and summary["failed_case_ids"]:
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
