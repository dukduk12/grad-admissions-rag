"""Install a reviewed snapshot atomically. No live crawling at chat time."""
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

import yaml

from .database import connection

FILE = Path(__file__).resolve().parents[2] / "config" / "profiles.yaml"
DOMAINS = {"snu": "snu.ac.kr", "korea": "korea.ac.kr", "unist": "unist.ac.kr"}


def snapshot(path=FILE):
    for school, pages in yaml.safe_load(path.read_text(encoding="utf-8")).items():
        for page in pages:
            url = urlsplit(page["url"])
            if url.scheme != "https" or not (url.hostname or "").endswith("." + DOMAINS[school]):
                raise ValueError("Unapproved profile source")
            for key, (ko, en) in page["facts"].items():
                campus = key in {"gwanak", "seoul", "sejong", "ulsan"}
                fields = (school, "location" if campus else key, key if campus else "",
                          page.get("scope", "university"), ko, en, page["url"])
                digest = hashlib.sha256(json.dumps(fields).encode()).hexdigest()
                yield (*fields, page["verified"], digest)


def sync():
    rows = list(snapshot())
    if {r[0] for r in rows} != set(DOMAINS):
        raise ValueError("Incomplete university snapshot")
    with connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(320971)")
        conn.execute("""CREATE TABLE IF NOT EXISTS university_profiles (
            university_id text, category text, campus text, scope text NOT NULL,
            content_ko text NOT NULL, content_en text NOT NULL, source_url text NOT NULL,
            verified_at date NOT NULL, content_hash text NOT NULL,
            PRIMARY KEY(university_id,category,campus))""")
        with conn.cursor() as cur:
            cur.executemany("""INSERT INTO university_profiles AS p VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (university_id,category,campus) DO UPDATE SET
                scope=excluded.scope,content_ko=excluded.content_ko,content_en=excluded.content_en,
                source_url=excluded.source_url,verified_at=excluded.verified_at,content_hash=excluded.content_hash
                WHERE p.content_hash<>excluded.content_hash OR p.verified_at<>excluded.verified_at""", rows)
        conn.execute("DELETE FROM university_profiles WHERE NOT(content_hash=ANY(%s))", ([r[-1] for r in rows],))


def lookup(schools, category, campus):
    with connection() as conn:
        return conn.execute("""SELECT university_id, category, campus, scope, content_ko, content_en,
                                      source_url, verified_at, content_hash
                               FROM university_profiles WHERE university_id=ANY(%s) AND category=%s
                               AND (%s='' OR campus=%s) ORDER BY array_position(%s::text[],university_id),campus DESC""",
                            (schools, category, campus, campus, schools)).fetchall()


if __name__ == "__main__":
    sync()
