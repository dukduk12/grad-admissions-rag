"""Fill pgvector rows with local Ollama bge-m3 embeddings."""

import os

import numpy as np
import requests
from pgvector.psycopg import register_vector

from .database import connection


MODEL = "bge-m3"


def _vectors(base, texts):
    response = requests.post(f"{base}/api/embed", json={"model": MODEL, "input": texts, "keep_alive": "1h"}, timeout=180)
    response.raise_for_status()
    vectors = response.json()["embeddings"]
    if len(vectors) != len(texts) or any(len(vector) != 1024 for vector in vectors):
        raise RuntimeError("embedding response count or dimension mismatch")
    return vectors


def embed_pending(limit=None, batch_size=8):
    done = 0
    base = os.getenv("OLLAMA_URL", "http://ollama:11434").rstrip("/")
    while limit is None or done < limit:
        take = min(batch_size, limit - done) if limit is not None else batch_size
        with connection() as conn:
            rows = conn.execute("SELECT id,text_content FROM chunks WHERE embedding IS NULL ORDER BY id LIMIT %s", (take,)).fetchall()
        if not rows:
            break
        vectors = _vectors(base, [r[1] for r in rows])
        with connection() as conn:
            register_vector(conn)
            with conn.cursor() as cur:
                for (chunk_id, _), vector in zip(rows, vectors):
                    cur.execute("UPDATE chunks SET embedding=%s WHERE id=%s", (np.array(vector, dtype=np.float32), chunk_id))
        done += len(rows)
        print(f"embedded {done} chunks", flush=True)
    return done


def search(query, limit=5):
    base = os.getenv("OLLAMA_URL", "http://ollama:11434").rstrip("/")
    vector = np.array(_vectors(base, [query])[0], dtype=np.float32)
    with connection() as conn:
        register_vector(conn)
        rows = conn.execute("""SELECT d.source,d.title,d.url,c.text_content,
            round((1 - (c.embedding <=> %s))::numeric, 4) AS score
            FROM chunks c JOIN documents d ON d.id=c.document_id
            WHERE c.embedding IS NOT NULL ORDER BY c.embedding <=> %s LIMIT %s""",
            (vector, vector, limit)).fetchall()
    return [dict(source=r[0], title=r[1], url=r[2], snippet=r[3][:240], score=float(r[4])) for r in rows]
