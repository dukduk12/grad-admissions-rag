"""Curated admission-round PDF ingestion, separate from HTML crawling."""

import hashlib
import os
import re
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

import numpy as np
import pymupdf
import requests
import yaml
from pgvector.psycopg import register_vector

from . import database
from .embedding import _vectors
from .scraper import Collector


MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 60


def read_manifest():
    return yaml.safe_load(Path("backend/config/pdf_manifest.yaml").read_text(encoding="utf-8"))["rounds"]


def extract_pages(payload: bytes) -> tuple[list[tuple[int, str]], int]:
    if not payload.startswith(b"%PDF"):
        raise ValueError("response is not a PDF")
    with pymupdf.open(stream=payload, filetype="pdf") as pdf:
        if pdf.is_encrypted:
            raise ValueError("encrypted PDF is not supported")
        if len(pdf) > MAX_PAGES:
            raise ValueError(f"PDF has {len(pdf)} pages; limit is {MAX_PAGES}")
        pages = []
        for number, page in enumerate(pdf, 1):
            text = page.get_text("text", sort=True)
            text = re.sub(r"[ \t]+", " ", text)
            text = re.sub(r"\n{3,}", "\n\n", text).strip()
            if len(text) >= 40:
                pages.append((number, text))
        if sum(len(text) for _, text in pages) < 1000:
            raise ValueError("PDF has too little extractable text; OCR review required")
        return pages, len(pdf)


class PdfPipeline:
    def __init__(self):
        self.sources = yaml.safe_load(Path("backend/config/sources.yaml").read_text(encoding="utf-8"))["sources"]

    def _download(self, item):
        source = self.sources[item["source"]]
        parent, pdf_url = item["parent_url"], item["pdf_url"]
        if urlparse(parent).netloc != source["domain"] or urlparse(pdf_url).netloc != source["domain"]:
            raise ValueError("PDF and parent must stay on the configured source domain")
        collector = Collector(source)
        if not collector.robot.can_fetch(collector.agent, pdf_url):
            raise PermissionError("robots.txt disallows PDF URL")
        collector.get(parent)  # Establish a same-site session; SNU requires its referer.
        wait = collector.delay - (time.monotonic() - collector.last_request)
        if wait > 0:
            time.sleep(wait)
        response = collector.session.get(pdf_url, headers={"Referer": parent}, timeout=45, stream=True, allow_redirects=True)
        response.raise_for_status()
        if urlparse(response.url).netloc != source["domain"]:
            raise ValueError("PDF redirect left the source domain")
        size = int(response.headers.get("content-length") or 0)
        if size > MAX_BYTES:
            raise ValueError("PDF exceeds 20 MB limit")
        parts, total = [], 0
        for part in response.iter_content(65536):
            total += len(part)
            if total > MAX_BYTES:
                raise ValueError("PDF exceeds 20 MB limit")
            parts.append(part)
        payload = b"".join(parts)
        if not payload.startswith(b"%PDF"):
            raise ValueError("download returned non-PDF content")
        return payload

    def ingest(self, key: str):
        manifest = read_manifest()
        if key not in manifest:
            raise KeyError(f"unknown PDF round: {key}")
        item = manifest[key]
        payload = self._download(item)
        pages, page_count = extract_pages(payload)
        text = "\n\n".join(f"Page {number}\n{body}" for number, body in pages)
        digest = hashlib.sha256(text.encode()).hexdigest()
        file_digest = hashlib.sha256(payload).hexdigest()
        url = item["pdf_url"]
        with database.connection() as conn:
            old = conn.execute("SELECT id,content_hash FROM documents WHERE url=%s", (url,)).fetchone()
            if old and old[1] == digest:
                database.event(item["source"], url, "unchanged", f"PDF {key}")
                return {"round": key, "action": "unchanged", "pages": page_count, "embedded_chunks": 0, "url": url}
            published = item.get("published_at")
            if isinstance(published, str):
                published = date.fromisoformat(published)
            row = conn.execute("""INSERT INTO documents
                (source,url,title,text_content,content_hash,published_at,academic_year,semester,entry_term,
                 source_type,parent_url,admission_round,page_count,file_sha256)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'pdf',%s,%s,%s,%s)
                ON CONFLICT(url) DO UPDATE SET title=EXCLUDED.title,text_content=EXCLUDED.text_content,
                  content_hash=EXCLUDED.content_hash,published_at=EXCLUDED.published_at,
                  academic_year=EXCLUDED.academic_year,semester=EXCLUDED.semester,entry_term=EXCLUDED.entry_term,
                  source_type='pdf',parent_url=EXCLUDED.parent_url,admission_round=EXCLUDED.admission_round,
                  page_count=EXCLUDED.page_count,file_sha256=EXCLUDED.file_sha256,updated_at=now()
                RETURNING id""", (item["source"],url,item["title"],text,digest,published,item["academic_year"],
                                 item["semester"],f"{item['academic_year']}-{item['semester']}",item["parent_url"],
                                 item["admission_round"],page_count,file_digest)).fetchone()
            document_id = row[0]
            conn.execute("DELETE FROM chunks WHERE document_id=%s", (document_id,))
            chunk_rows = []
            for number, body in pages:
                for chunk in database.chunks(body, size=800, overlap=120):
                    chunk_rows.append((document_id, len(chunk_rows), f"Page {number}\n{chunk}", number))
            with conn.cursor() as cur:
                cur.executemany("INSERT INTO chunks(document_id,chunk_index,text_content,page_number) VALUES (%s,%s,%s,%s)", chunk_rows)
        embedded = 0
        while True:
            with database.connection() as conn:
                rows = conn.execute("SELECT id,text_content FROM chunks WHERE document_id=%s AND embedding IS NULL ORDER BY id LIMIT 8", (document_id,)).fetchall()
            if not rows:
                break
            vectors = _vectors(os.getenv("OLLAMA_URL", "http://ollama:11434").rstrip("/"), [r[1] for r in rows])
            with database.connection() as conn:
                register_vector(conn)
                with conn.cursor() as cur:
                    for (chunk_id, _), vector in zip(rows, vectors):
                        cur.execute("UPDATE chunks SET embedding=%s WHERE id=%s", (np.array(vector, dtype=np.float32), chunk_id))
            embedded += len(rows)
        action = "updated" if old else "inserted"
        database.event(item["source"], url, action, f"PDF {key}; {page_count} pages; {embedded} chunks")
        return {"round": key, "action": action, "pages": page_count, "text_pages": len(pages),
                "embedded_chunks": embedded, "url": url}
