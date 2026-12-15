"""Re-runnable HTML collection shared by CLI and the operations UI."""

from . import database as db
from .scraper import Collector


def crawl(source, config, page_limit, document_limit):
    collector = Collector(config)
    counters = {"inserted": 0, "updated": 0, "unchanged": 0,
                "duplicate": 0, "skipped": 0, "errors": 0}
    seen = set()
    urls = list(config.get("static_urls", []))
    for page in range(1, min(page_limit or config["max_pages"], config["max_pages"]) + 1):
        listing = collector.list_url(source, page)
        try:
            links = collector.detail_links(source, collector.get(listing))
            urls.extend(links)
            db.event(source, listing, "listed", f"{len(links)} detail links")
            if not links:
                break
        except Exception as exc:
            counters["errors"] += 1
            db.event(source, listing, "error", str(exc))
            break
    for url in urls:
        if url in seen:
            continue
        seen.add(url)
        if url in config.get("holdout_urls", []):
            counters["skipped"] += 1
            db.event(source, url, "skipped", "reserved for live refresh demo")
            continue
        if document_limit and sum(counters[k] for k in ("inserted", "updated", "unchanged")) >= document_limit:
            break
        try:
            doc = collector.extract(source, url, collector.get(url))
            result = db.save_document(doc) if doc else "skipped"
            counters[result] += 1
            db.event(source, url, result, doc["title"] if doc else "short or off-topic")
        except Exception as exc:
            counters["errors"] += 1
            db.event(source, url, "error", str(exc))
    return counters
