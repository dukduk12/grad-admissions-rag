"""Recompute deterministic scores from saved API traces after gold-label corrections."""

import argparse
import json
from pathlib import Path

from evaluation.run import checks, retrieval_rank_metrics, summarize


def rescore(path, cases):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        if "summary" in row:
            continue
        if row.get("error"):
            rows.append(row)
            continue
        case = cases[row["id"]]
        ids = row["source_ids"]
        sources = [{"url": identifier.split("#page=")[0]} for identifier in ids]
        steps = [{"tool": name} for name in row.get("tools", [])]
        row["reference_context_ids"] = case.get("reference_context_ids", [])
        row["checks"] = checks(case, row["answer"], sources, steps)
        recall, mrr = retrieval_rank_metrics(ids, row["reference_context_ids"],
                                              reference_groups=case.get("reference_context_groups"))
        row["scores"]["recall_at_3"] = recall
        row["scores"]["mrr_at_3"] = mrr
        if row["reference_context_ids"]:
            # RAGAS ID precision is the relevant retrieved-ID fraction.
            relevant = set(row["reference_context_ids"])
            hits = sum(identifier in relevant for identifier in ids)
            row["scores"]["id_based_context_precision"] = hits / len(ids) if ids else 0.0
            row["scores"]["id_based_context_recall"] = hits / len(relevant)
        rows.append(row)
    return rows


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("inputs", nargs="+", type=Path)
    args = parser.parse_args()
    cases = {case["id"]: case for case in json.loads(Path("evaluation/cases.json").read_text(encoding="utf-8"))}
    for path in args.inputs:
        rows = rescore(path, cases)
        original_summary = next((json.loads(line)["summary"] for line in path.read_text(encoding="utf-8").splitlines()
                                 if "summary" in json.loads(line)), {})
        summary = summarize(rows, original_summary.get("generator_model"), original_summary.get("judge_model"),
                            original_summary.get("prompt_version"), original_summary.get("supervisor_prompt_version"))
        print(json.dumps({"file": str(path), "summary": summary}, ensure_ascii=False))


if __name__ == "__main__":
    main()
