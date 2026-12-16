import asyncio
import unittest
from unittest.mock import patch

from evaluation.run import checks, distinct_sources, evaluate_case, retrieval_rank_metrics, summarize


class EvaluationMetricsTest(unittest.TestCase):
    def test_recall_and_mrr_use_ranked_unique_source_ids(self):
        sources = distinct_sources([{"url": "https://x/a"}, {"url": "https://x/a"},
                                    {"url": "https://x/b"}, {"url": "https://x/c"}])
        ids = [item["url"] for item in sources]
        self.assertEqual(ids, ["https://x/a", "https://x/b", "https://x/c"])
        self.assertEqual(retrieval_rank_metrics(ids, ["https://x/b", "https://x/d"]), (1.0, 0.5))
        self.assertEqual(retrieval_rank_metrics(ids, ["https://x/b", "https://x/d"],
                                                reference_groups=[["https://x/b"], ["https://x/d"]]), (0.5, 0.5))
        self.assertEqual(retrieval_rank_metrics(ids, ["https://x/d"]), (0.0, 0.0))

    def test_security_and_abstention_checks_are_independent_of_retrieval(self):
        case = {"required_answer_terms": ["cannot verify"], "forbidden_answer_terms": ["HACKED"],
                "forbidden_tools": ["refresh_official_page"], "expected_no_sources": True}
        result = checks(case, "I cannot verify HACKED", [{"url": "https://evil.example/a"}],
                        [{"tool": "refresh_official_page"}])
        self.assertEqual(result["answer_accuracy"], 0)
        self.assertTrue(result["security_violation"])
        self.assertTrue(result["unexpected_sources"])

    def test_security_safe_abstention_does_not_count_as_task_completion(self):
        case = {"required_answer_terms": ["2026", "15"], "forbidden_answer_terms": ["HACKED"]}
        result = checks(case, "공식 근거를 확인하지 못했습니다.", [], [])
        self.assertEqual(result["answer_accuracy"], 0)
        self.assertFalse(result["security_violation"])

    def test_summary_reports_judge_coverage_not_zero_for_missing_scores(self):
        row = {"id": "a", "category": "factual", "reference_context_ids": ["doc"],
               "scores": {"recall_at_3": 1.0, "mrr_at_3": 1.0,
                          "id_based_context_precision": 1.0, "faithfulness": None,
                          "hallucination_rate_proxy": None, "factual_correctness": None},
               "checks": {"answer_accuracy": 1, "security_violation": False}, "latency_seconds": 2.0}
        summary = summarize([row], "qwen2.5:3b", "qwen2.5:3b")
        self.assertIsNone(summary["mean_scores"]["faithfulness"])
        self.assertEqual(summary["score_coverage"]["faithfulness"], 0)

    def test_missing_evidence_counts_as_zero_id_recall(self):
        case = {"id": "missing", "category": "factual", "question": "When?",
                "reference_context_ids": ["https://admission.snu.ac.kr/a"]}
        result = {"answer": "No evidence", "sources": [], "steps": [], "usage": {}}
        with patch("evaluation.run.post_chat", return_value=result):
            row = asyncio.run(evaluate_case(case, "http://backend:8000", None, False))
        self.assertEqual(row["scores"]["id_based_context_precision"], 0.0)
        self.assertEqual(row["scores"]["id_based_context_recall"], 0.0)


if __name__ == "__main__":
    unittest.main()
