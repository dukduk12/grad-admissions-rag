import os
from contextlib import contextmanager

import psycopg


@contextmanager
def connection():
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        yield conn


def save_document(doc):
    with connection() as conn:
        row = conn.execute("SELECT id, content_hash FROM documents WHERE url=%s", (doc["url"],)).fetchone()
        if row and row[1] == doc["content_hash"]:
            conn.execute("UPDATE documents SET collected_at=now() WHERE id=%s", (row[0],))
            return "unchanged"
        duplicate = conn.execute("SELECT 1 FROM documents WHERE source=%s AND content_hash=%s AND url<>%s LIMIT 1",
                                 (doc["source"], doc["content_hash"], doc["url"])).fetchone()
        if duplicate:
            return "duplicate"
        with conn.cursor() as cur:
            cur.execute("""INSERT INTO documents
                (source,url,title,text_content,content_hash,published_at,academic_year,semester,entry_term)
                VALUES (%(source)s,%(url)s,%(title)s,%(text_content)s,%(content_hash)s,
                %(published_at)s,%(academic_year)s,%(semester)s,%(entry_term)s)
                ON CONFLICT (url) DO UPDATE SET
                title=EXCLUDED.title,text_content=EXCLUDED.text_content,
                content_hash=EXCLUDED.content_hash,published_at=EXCLUDED.published_at,
                academic_year=EXCLUDED.academic_year,semester=EXCLUDED.semester,
                entry_term=EXCLUDED.entry_term,collected_at=now(),updated_at=now() RETURNING id""", doc)
            document_id = cur.fetchone()[0]
            cur.execute("DELETE FROM chunks WHERE document_id=%s", (document_id,))
            for index, chunk in enumerate(chunks(doc["text_content"])):
                cur.execute("INSERT INTO chunks(document_id,chunk_index,text_content) VALUES (%s,%s,%s)", (document_id,index,chunk))
        return "updated" if row else "inserted"


def chunks(text, size=800, overlap=120):
    if not text:
        return
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            boundary = text.rfind(" ", start + size // 2, end)
            if boundary > start:
                end = boundary
        yield text[start:end].strip()
        if end == len(text):
            break
        start = max(start + 1, end - overlap)


def event(source, url, status, detail=""):
    with connection() as conn:
        conn.execute("INSERT INTO crawl_events(source,url,status,detail) VALUES (%s,%s,%s,%s)",
                     (source,url,status,detail[:1000]))


def stats():
    with connection() as conn:
        counts = conn.execute("SELECT source,count(*) FROM documents GROUP BY source ORDER BY source").fetchall()
        chunk_count = conn.execute("SELECT count(*),count(embedding) FROM chunks").fetchone()
        events = conn.execute("SELECT status,count(*) FROM crawl_events GROUP BY status ORDER BY status").fetchall()
        types = conn.execute("SELECT source_type,count(*) FROM documents GROUP BY source_type ORDER BY source_type").fetchall()
    return {"documents": dict(counts), "document_types": dict(types), "chunks": chunk_count[0], "embedded_chunks": chunk_count[1], "events": dict(events)}
