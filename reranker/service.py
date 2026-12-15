"""Local multilingual cross-encoder reranking service."""

import math
import os
from functools import lru_cache

from fastapi import FastAPI
from pydantic import BaseModel, Field


MODEL = os.getenv("RERANK_MODEL", "BAAI/bge-reranker-v2-m3")
app = FastAPI(title="Local Reranker")


class RerankRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    passages: list[str] = Field(min_length=1, max_length=20)


@lru_cache(maxsize=1)
def cross_encoder():
    from sentence_transformers import CrossEncoder

    return CrossEncoder(MODEL, device="cpu", max_length=512)


@app.on_event("startup")
def preload():
    cross_encoder()


@app.get("/health")
def health():
    return {"state": "ready" if cross_encoder.cache_info().currsize else "loading", "model": MODEL}


@app.post("/rerank")
def rerank(request: RerankRequest):
    import torch

    pairs = [(request.query, passage[:3000]) for passage in request.passages]
    raw = cross_encoder().predict(pairs, batch_size=4, show_progress_bar=False,
                                  activation_fn=torch.nn.Identity())
    scores = [float(1 / (1 + math.exp(-max(-50, min(50, float(value)))))) for value in raw]
    return {"model": MODEL, "scores": scores}
