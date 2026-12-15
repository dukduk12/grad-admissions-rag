from backend.admissions.infrastructure import collection


def test_crawl_preserves_holdout_and_records_duplicate(monkeypatch):
    holdout = "https://example.org/holdout"
    duplicate = "https://example.org/duplicate"
    saved = []
    events = []

    class FakeCollector:
        def __init__(self, config):
            pass

        def list_url(self, source, page):
            return "https://example.org/list"

        def get(self, url):
            return url

        def detail_links(self, source, listing):
            return [holdout, duplicate]

        def extract(self, source, url, response):
            return {"url": url, "title": "Duplicate notice"}

    monkeypatch.setattr(collection, "Collector", FakeCollector)
    monkeypatch.setattr(collection.db, "save_document", lambda doc: saved.append(doc["url"]) or "duplicate")
    monkeypatch.setattr(collection.db, "event", lambda *args: events.append(args))
    counts = collection.crawl("unist", {"max_pages": 1, "holdout_urls": [holdout]}, 1, None)
    assert counts["skipped"] == 1
    assert counts["duplicate"] == 1
    assert counts["errors"] == 0
    assert saved == [duplicate]
    assert any(event[1] == holdout and event[2] == "skipped" for event in events)
