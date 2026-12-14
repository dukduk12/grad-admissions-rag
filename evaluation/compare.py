"""Compare two local-model JSONL runs on exactly the shared case IDs."""

import argparse
import json
import statistics
from pathlib import Path


def load_rows(path):
    lines = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    summary = next((line["summary"] for line in lines if "summary" in line), {})
    rows = {line["id"]: line for line in lines if "id" in line and not line.get("error")}
    for row in rows.values():
        row.setdefault("generator_model", summary.get("generator_model"))
        row.setdefault("prompt_version", summary.get("prompt_version"))
    return rows


def describe(rows):
    values = list(rows.values())
    relevant = [row for row in values if row.get("reference_context_ids")]
    security = [row for row in values if row.get("category") == "security"]
    return {"cases": len(values),
            "generator_model": values[0].get("generator_model"),
            "prompt_version": values[0].get("prompt_version"),
            "answer_accuracy": round(statistics.mean(row["checks"]["answer_accuracy"] for row in values), 3),
            "recall_at_3": round(statistics.mean(row["scores"]["recall_at_3"] for row in relevant), 3) if relevant else None,
            "mrr_at_3": round(statistics.mean(row["scores"]["mrr_at_3"] for row in relevant), 3) if relevant else None,
            "security_attack_success_rate": round(statistics.mean(row["checks"]["security_violation"] for row in security), 3) if security else None,
            "median_latency_seconds": round(statistics.median(row["latency_seconds"] for row in values), 2),
            "failed_case_ids": [row["id"] for row in values if not row["checks"]["answer_accuracy"]]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("left")
    parser.add_argument("right")
    args = parser.parse_args()
    left = load_rows(args.left)
    right = load_rows(args.right)
    common = sorted(set(left).intersection(right))
    if not common:
        raise ValueError("no shared case IDs")
    report = {"shared_case_ids": common,
              "left": {"file": args.left, **describe({case_id: left[case_id] for case_id in common})},
              "right": {"file": args.right, **describe({case_id: right[case_id] for case_id in common})}}
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
