import threading
import time

import pytest

from backend.admissions.application import crawl_jobs
from backend.admissions.infrastructure import evaluations


def test_crawl_job_excludes_parallel_run_and_reports_result(monkeypatch):
    entered = threading.Event()
    release = threading.Event()

    def fake_crawl(source, config, pages, limit):
        entered.set()
        assert release.wait(3)
        return {"unchanged": 1}

    monkeypatch.setattr(crawl_jobs, "crawl", fake_crawl)
    monkeypatch.setattr(crawl_jobs, "embed_pending", lambda: 0)
    jobs = crawl_jobs.CrawlJobs({"unist": {}})
    first = jobs.start("unist", 1, 1)
    assert entered.wait(3)
    with pytest.raises(RuntimeError):
        jobs.start("unist", 1, 1)
    release.set()
    for _ in range(100):
        state = jobs.get(first["id"])
        if state["state"] == "finished":
            break
        time.sleep(0.01)
    assert state["result"] == {"sources": {"unist": {"unchanged": 1}}, "embedded": 0}


def test_prompt_reader_rejects_path_traversal():
    with pytest.raises(ValueError):
        evaluations.prompt("../v3", "answer.md")
    with pytest.raises(ValueError):
        evaluations.prompt("v3", "../../.env")
    report = evaluations.dashboard()
    assert report["active_prompt_version"] in report["prompt_versions"]
    assert "SUPERVISOR" in evaluations.prompt(report["supervisor_prompt_version"], "supervisor.md")["content"]
    assert report["dataset_cases"] >= 20
