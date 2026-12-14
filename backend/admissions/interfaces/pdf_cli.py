"""Explicit PDF ingestion command, separate from the HTML crawl command."""

import argparse
import json

from ..infrastructure.pdf_pipeline import PdfPipeline, read_manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["list", "ingest"])
    parser.add_argument("--round", dest="round_key")
    args = parser.parse_args()
    manifest = read_manifest()
    if args.command == "list":
        print(json.dumps({key: {"title": value["title"], "pdf_url": value["pdf_url"]} for key, value in manifest.items()}, ensure_ascii=False, indent=2))
        return
    pipeline = PdfPipeline()
    names = [args.round_key] if args.round_key else list(manifest)
    for name in names:
        print(json.dumps(pipeline.ingest(name), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
