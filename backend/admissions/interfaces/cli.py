import argparse
import json
from pathlib import Path

import yaml

from ..infrastructure import database as db
from ..infrastructure.embedding import embed_pending, search
from ..infrastructure.scraper import Collector


def crawl(source, config, page_limit, document_limit):
    collector = Collector(config)
    counters = {"inserted": 0, "updated": 0, "unchanged": 0, "duplicate": 0, "skipped": 0, "errors": 0}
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
            print(f"ERROR {listing}: {exc}", flush=True)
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
            print(f"{source} {result}: {url}", flush=True)
        except Exception as exc:
            counters["errors"] += 1
            db.event(source, url, "error", str(exc))
            print(f"ERROR {url}: {exc}", flush=True)
    return counters


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="command", required=True)
    c = sub.add_parser("crawl")
    c.add_argument("--source", choices=["snu", "korea", "unist", "all"], default="all")
    c.add_argument("--pages", type=int)
    c.add_argument("--limit", type=int)
    sub.add_parser("stats")
    e = sub.add_parser("embed")
    e.add_argument("--limit", type=int)
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=5)
    args = p.parse_args()
    if args.command == "stats":
        print(json.dumps(db.stats(), ensure_ascii=False, default=str, indent=2))
        return
    if args.command == "embed":
        print(json.dumps({"embedded": embed_pending(args.limit)}, ensure_ascii=False))
        return
    if args.command == "search":
        print(json.dumps(search(args.query, args.limit), ensure_ascii=False, indent=2))
        return
    sources = yaml.safe_load(Path("backend/config/sources.yaml").read_text(encoding="utf-8"))["sources"]
    names = sources if args.source == "all" else [args.source]
    for name in names:
        print(json.dumps({name: crawl(name, sources[name], args.pages, args.limit)}, ensure_ascii=False), flush=True)
    print(json.dumps(db.stats(), ensure_ascii=False, default=str, indent=2))


if __name__ == "__main__":
    main()
