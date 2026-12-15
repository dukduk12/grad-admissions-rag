import argparse
import json
from pathlib import Path

import yaml

from ..infrastructure import database as db
from ..infrastructure.embedding import embed_pending, search
from ..infrastructure.collection import crawl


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
