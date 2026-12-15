"""Bounded, read-only views of the crawl log and knowledge base."""

from . import database


def overview():
    with database.connection() as conn:
        rows = conn.execute("""SELECT d.source,count(DISTINCT d.id),count(c.id),count(c.embedding)
            FROM documents d LEFT JOIN chunks c ON c.document_id=d.id
            GROUP BY d.source ORDER BY d.source""").fetchall()
        types = conn.execute("SELECT source_type,count(*) FROM documents GROUP BY source_type ORDER BY source_type").fetchall()
    return {"by_source": [{"source": row[0], "documents": row[1],
                            "chunks": row[2], "embedded_chunks": row[3]} for row in rows],
            "by_type": [{"type": row[0], "documents": row[1]} for row in types]}


def crawl_events(limit=50):
    with database.connection() as conn:
        rows = conn.execute("""SELECT source,url,status,detail,occurred_at
            FROM crawl_events ORDER BY id DESC LIMIT %s""", (limit,)).fetchall()
    return [{"source": row[0], "url": row[1], "status": row[2], "detail": row[3],
             "occurred_at": row[4].isoformat()} for row in rows]


def documents(source=None, source_type=None, limit=50, offset=0):
    with database.connection() as conn:
        total = conn.execute("""SELECT count(*) FROM documents
            WHERE (%s::text IS NULL OR source=%s) AND (%s::text IS NULL OR source_type=%s)""",
            (source, source, source_type, source_type)).fetchone()[0]
        rows = conn.execute("""SELECT d.id,d.source,d.source_type,d.title,d.url,d.academic_year,
                d.published_at,d.collected_at,count(c.id),count(c.embedding)
            FROM documents d LEFT JOIN chunks c ON c.document_id=d.id
            WHERE (%s::text IS NULL OR d.source=%s) AND (%s::text IS NULL OR d.source_type=%s)
            GROUP BY d.id ORDER BY d.collected_at DESC,d.id DESC LIMIT %s OFFSET %s""",
            (source, source, source_type, source_type, limit, offset)).fetchall()
    return {"total": total, "items": [
        {"id": row[0], "source": row[1], "source_type": row[2], "title": row[3],
         "url": row[4], "academic_year": row[5],
         "published_at": row[6].isoformat() if row[6] else None,
         "collected_at": row[7].isoformat(), "chunks": row[8], "embedded_chunks": row[9]}
        for row in rows]}


def document(document_id):
    with database.connection() as conn:
        row = conn.execute("""SELECT id,source,source_type,title,url,academic_year,semester,
                entry_term,published_at,collected_at,updated_at,length(text_content)
            FROM documents WHERE id=%s""", (document_id,)).fetchone()
        if not row:
            return None
        chunks = conn.execute("""SELECT chunk_index,page_number,length(text_content),
                embedding IS NOT NULL,left(text_content,1200)
            FROM chunks WHERE document_id=%s ORDER BY chunk_index""", (document_id,)).fetchall()
    return {"id": row[0], "source": row[1], "source_type": row[2], "title": row[3],
            "url": row[4], "academic_year": row[5], "semester": row[6], "entry_term": row[7],
            "published_at": row[8].isoformat() if row[8] else None,
            "collected_at": row[9].isoformat(), "updated_at": row[10].isoformat(),
            "characters": row[11], "chunks": [
                {"index": item[0], "page_number": item[1], "characters": item[2],
                 "embedded": item[3], "text": item[4]} for item in chunks]}
