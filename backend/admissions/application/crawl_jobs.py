"""Run a bounded collection and embedding pass without blocking the web UI."""

import threading
from datetime import datetime, timezone
from uuid import uuid4

from ..infrastructure.embedding import embed_pending
from ..infrastructure.collection import crawl


class CrawlJobs:
    def __init__(self, source_configs):
        self.source_configs = source_configs
        self.lock = threading.Lock()
        self.jobs = {}

    def start(self, source, pages, limit):
        names = list(self.source_configs) if source == "all" else [source]
        if any(name not in self.source_configs for name in names):
            raise ValueError("Unknown source")
        with self.lock:
            if any(job["state"] in ("queued", "running") for job in self.jobs.values()):
                raise RuntimeError("A collection job is already running")
            job_id = str(uuid4())
            job = {"id": job_id, "source": source, "pages": pages, "limit": limit,
                   "state": "queued", "started_at": datetime.now(timezone.utc).isoformat(),
                   "finished_at": None, "result": None, "error": None}
            self.jobs[job_id] = job
        threading.Thread(target=self._run, args=(job_id, names, pages, limit), daemon=True).start()
        return dict(job)

    def _run(self, job_id, names, pages, limit):
        with self.lock:
            self.jobs[job_id]["state"] = "running"
        try:
            counts = {name: crawl(name, self.source_configs[name], pages, limit) for name in names}
            embedded = embed_pending()
            result, error, state = {"sources": counts, "embedded": embedded}, None, "finished"
        except Exception as exc:
            result, error, state = None, f"{type(exc).__name__}: {str(exc)[:300]}", "failed"
        with self.lock:
            self.jobs[job_id].update(state=state, result=result, error=error,
                                     finished_at=datetime.now(timezone.utc).isoformat())

    def get(self, job_id):
        with self.lock:
            job = self.jobs.get(job_id)
            return dict(job) if job else None

    def latest(self):
        with self.lock:
            return dict(next(reversed(self.jobs.values()))) if self.jobs else None
