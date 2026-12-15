"""Monthly local collection and embedding, using a cron trigger in Seoul time."""

import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import yaml
from apscheduler.schedulers.blocking import BlockingScheduler

from ..infrastructure import database
from ..infrastructure.collection import crawl
from ..infrastructure.embedding import embed_pending
from ..infrastructure.pdf_pipeline import PdfPipeline, read_manifest


LOG = logging.getLogger(__name__)
TIMEZONE = ZoneInfo("Asia/Seoul")
LOCK_ID = 0x33485241


def run_once():
    """Collect HTML and approved PDFs, then embed any pending HTML chunks."""
    with database.connection() as lock_conn:
        acquired = lock_conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_ID,)).fetchone()[0]
        if not acquired:
            LOG.warning("Monthly collection skipped: another scheduled run is active")
            return {"state": "skipped", "reason": "already running"}
        try:
            sources = yaml.safe_load(Path("backend/config/sources.yaml").read_text(encoding="utf-8"))["sources"]
            html = {name: crawl(name, config, config["max_pages"], None)
                    for name, config in sources.items()}
            embedded = embed_pending()
            pipeline = PdfPipeline()
            pdf = {key: pipeline.ingest(key) for key in read_manifest()}
            result = {"state": "finished", "html": html, "embedded_html_chunks": embedded, "pdf": pdf}
            database.event("scheduler", "monthly://official-admissions", "finished",
                           json.dumps(result, ensure_ascii=False)[:1000])
            LOG.info("Monthly collection finished: %s", result)
            return result
        except Exception as exc:
            database.event("scheduler", "monthly://official-admissions", "error", str(exc))
            LOG.exception("Monthly collection failed")
            raise
        finally:
            lock_conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK_ID,))


def make_scheduler():
    scheduler = BlockingScheduler(timezone=TIMEZONE)
    scheduler.add_job(run_once, "cron", day=1, hour=3, minute=0,
                      id="monthly-admissions-refresh", coalesce=True,
                      max_instances=1, misfire_grace_time=3600)
    return scheduler


def main():
    logging.basicConfig(level=logging.INFO)
    scheduler = make_scheduler()
    LOG.info("Monthly collection scheduled for day 1 at 03:00 Asia/Seoul; now=%s",
             datetime.now(TIMEZONE).isoformat())
    scheduler.start()


if __name__ == "__main__":
    main()
