"""Hybrid candidate retrieval with reciprocal rank fusion."""

import re

import numpy as np
from pgvector.psycopg import register_vector

from . import database


STOPWORDS = {"the", "and", "for", "what", "when", "where", "how", "does", "with", "from",
             "is", "are", "was", "were", "can", "about", "please", "graduate", "admission"}


def lexical_query(question):
    words = re.findall(r"[가-힣A-Za-z0-9]{2,}", question.casefold())
    tokens = []
    for word in words:
        if word not in STOPWORDS and word not in tokens:
            tokens.append(word)
    return " | ".join(tokens[:12])


def fuse(vector_rows, lexical_rows, limit=20, rank_constant=60):
    candidates = {}
    for kind, rows in (("vector", vector_rows), ("lexical", lexical_rows)):
        for rank, row in enumerate(rows, 1):
            key = row["id"]
            item = candidates.setdefault(key, {**row, "rrf": 0.0,
                                               "vector_score": None, "lexical_score": None})
            item["rrf"] += 1 / (rank_constant + rank)
            item[f"{kind}_score"] = row["score"]
    return sorted(candidates.values(), key=lambda row: (-row["rrf"], row["id"]))[:limit]


def candidates(question, embedding, source=None, year=None, count=30):
    vector = np.array(embedding, dtype=np.float32)
    query = lexical_query(question)
    with database.connection() as conn:
        register_vector(conn)
        vector_rows = conn.execute("""SELECT c.id,d.source,d.title,d.url,c.text_content,
                    (1-(c.embedding <=> %s))::float AS score,d.published_at,d.academic_year,
                    d.collected_at,d.source_type,d.parent_url,d.admission_round,c.page_number,c.chunk_index
                FROM chunks c JOIN documents d ON d.id=c.document_id
                WHERE c.embedding IS NOT NULL AND (%s::text IS NULL OR d.source=%s)
                    AND (%s::smallint IS NULL OR d.academic_year=%s)
                ORDER BY c.embedding <=> %s LIMIT %s""",
                (vector, source, source, year, year, vector, count)).fetchall()
        if query:
            lexical_rows = conn.execute("""WITH q AS (SELECT to_tsquery('simple', %s) AS terms)
                SELECT c.id,d.source,d.title,d.url,c.text_content,
                    ts_rank_cd(to_tsvector('simple', c.text_content),q.terms)::float AS score,
                    d.published_at,d.academic_year,d.collected_at,d.source_type,
                    d.parent_url,d.admission_round,c.page_number,c.chunk_index
                FROM chunks c JOIN documents d ON d.id=c.document_id CROSS JOIN q
                WHERE c.embedding IS NOT NULL AND (%s::text IS NULL OR d.source=%s)
                    AND (%s::smallint IS NULL OR d.academic_year=%s)
                    AND to_tsvector('simple',c.text_content) @@ q.terms
                ORDER BY score DESC,c.id DESC LIMIT %s""",
                (query, source, source, year, year, count)).fetchall()
        else:
            lexical_rows = []
    columns = ("id", "source", "title", "url", "snippet", "score", "published_at",
               "academic_year", "collected_at", "source_type", "parent_url", "admission_round", "page_number", "chunk_index")
    return fuse([dict(zip(columns, row)) for row in vector_rows],
                [dict(zip(columns, row)) for row in lexical_rows], limit=count)


def adjacent_chunks(hits):
    """One round trip. A replaced anchor ID cannot be joined to a newer document revision."""
    ids = [hit.chunk_id for hit in hits if hit.chunk_id is not None]
    if not ids:
        return {}
    with database.connection() as conn:
        rows = conn.execute("""SELECT a.id, b.chunk_index, b.page_number, b.text_content
            FROM chunks a JOIN chunks b ON b.document_id=a.document_id
             AND b.chunk_index IN (a.chunk_index-1, a.chunk_index+1)
            WHERE a.id = ANY(%s)""", (ids,)).fetchall()
    neighbors = {}
    for anchor, index, page, body in rows:
        neighbors.setdefault(anchor, {})[index] = (page, body)
    return neighbors
