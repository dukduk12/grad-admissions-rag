"""RAGAS evaluation against live FastAPI responses; never calls a cloud model."""

import argparse
import asyncio
import json
import math
import os
import re
from pathlib import Path

import requests
from ragas import SingleTurnSample
from ragas.metrics import Faithfulness, IDBasedContextPrecision


def context_id(source):
    page = source.get("page_number")
    return source["url"] + (f"#page={page}" if page else "")


def fetch_case(case, backend_url):
    response = requests.post(f"{backend_url}/chat", json={"question": case["question"]}, timeout=300)
    response.raise_for_status()
    result = response.json()
    if not result.get("answer") or not result.get("sources"):
        raise ValueError(f"{case['id']}: missing answer or retrieved sources")
    sample = SingleTurnSample(
        user_input=case["question"],
        response=result["answer"],
        retrieved_contexts=[source["snippet"] for source in result["sources"]],
        retrieved_context_ids=[context_id(source) for source in result["sources"]],
        reference_context_ids=case["reference_context_ids"],
    )
    return result, sample


async def evaluate_case(case, backend_url, judge):
    result, sample = fetch_case(case, backend_url)
    scores = {"id_based_context_precision": await IDBasedContextPrecision().single_turn_ascore(sample)}
    missing_terms = [term for term in case.get("required_answer_terms", []) if term.casefold() not in result["answer"].casefold()]
    missing_patterns = [pattern for pattern in case.get("required_answer_patterns", []) if not re.search(pattern, result["answer"])]
    if judge:
        scores["faithfulness"] = await Faithfulness(llm=judge).single_turn_ascore(sample)
    return {"id": case["id"], "question": case["question"], "answer": result["answer"],
            "source_ids": sample.retrieved_context_ids, "scores": scores,
            "missing_answer_terms": missing_terms,
            "missing_answer_patterns": missing_patterns,
            "prompt_tokens": result.get("usage", {}).get("prompt_eval_count"),
            "output_tokens": result.get("usage", {}).get("eval_count")}


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--retrieval-only", action="store_true", help="Skip the local Qwen judge and run only ID-based retrieval checks")
    parser.add_argument("--judge", action="store_true", help="Deprecated: the local Qwen judge is now the default")
    parser.add_argument("--limit", type=int, default=2)
    parser.add_argument("--case", help="Run one case by its ID")
    args = parser.parse_args()
    backend_url = os.getenv("BACKEND_URL", "http://backend:8000").rstrip("/")
    cases = json.loads(Path("evaluation/cases.json").read_text(encoding="utf-8"))
    cases = [case for case in cases if case["id"] == args.case] if args.case else cases[:args.limit]
    if not cases:
        raise ValueError("no evaluation cases selected")
    judge = None
    if not args.retrieval_only:
        from langchain_ollama import ChatOllama
        from ragas.llms import LangchainLLMWrapper

        judge = LangchainLLMWrapper(ChatOllama(
            model=os.getenv("QWEN_MODEL", "qwen2.5:3b"),
            base_url=os.getenv("OLLAMA_URL", "http://ollama:11434"),
            temperature=0,
        ))
    results = []
    for case in cases:
        row = await evaluate_case(case, backend_url, judge)
        print(json.dumps(row, ensure_ascii=False), flush=True)
        results.append(row)
    summary = {"cases": len(results), "mean_id_based_context_precision":
               sum(r["scores"]["id_based_context_precision"] for r in results) / len(results)}
    if not args.retrieval_only:
        valid_faithfulness = [r["scores"]["faithfulness"] for r in results
                              if isinstance(r["scores"].get("faithfulness"), (int, float))
                              and math.isfinite(r["scores"]["faithfulness"])]
        summary["judge_model"] = os.getenv("QWEN_MODEL", "qwen2.5:3b")
        summary["mean_faithfulness"] = (sum(valid_faithfulness) / len(valid_faithfulness)
                                        if valid_faithfulness else None)
        summary["faithfulness_valid_cases"] = len(valid_faithfulness)
    print(json.dumps({"summary": summary}, ensure_ascii=False), flush=True)
    if any(r["missing_answer_terms"] or r["missing_answer_patterns"] or r["scores"]["id_based_context_precision"] < 1 for r in results):
        raise SystemExit("evaluation failed: missing required facts or reference context")


if __name__ == "__main__":
    asyncio.run(main())
