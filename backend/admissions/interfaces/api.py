from functools import lru_cache
import json
from queue import Empty, Queue
from threading import Thread
from typing import Literal
from uuid import uuid4
import time

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from ..application.agent import AdmissionsAgent
from ..application.supervisor import SupervisorAgent
from ..application.web_agent import OfficialWebAgent
from ..application.crawl_jobs import CrawlJobs
from ..application.conversation_memory import ConversationMemory
from ..infrastructure import dashboard, database, evaluations, profiles, directory
from ..infrastructure.knowledge import PgKnowledge
from ..infrastructure.ollama import OllamaModel
from ..infrastructure import telemetry


class Message(BaseModel):
    role: str
    content: str = Field(max_length=2000)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    session_id: str | None = None
    history: list[Message] = Field(default_factory=list, max_length=20)


class CrawlJobRequest(BaseModel):
    source: Literal["snu", "korea", "unist", "all"] = "all"
    pages: int = Field(default=1, ge=1, le=20)
    limit: int = Field(default=20, ge=1, le=100)


class RefreshRequest(BaseModel):
    url: str = Field(min_length=1, max_length=1000)


@lru_cache
def services():
    profiles.sync()
    directory.install()
    knowledge = PgKnowledge()
    model = OllamaModel()
    return knowledge, SupervisorAgent(AdmissionsAgent(knowledge, model), OfficialWebAgent(knowledge, model), knowledge, model)


@lru_cache
def crawl_jobs():
    return CrawlJobs(services()[0].sources)


app = FastAPI(title="Graduate Admissions Agent", version="0.2.0")
conversation_memory = ConversationMemory()


@app.get("/health")
def health():
    knowledge, _ = services()
    status = knowledge.status()
    return {"ok": True, "documents": sum(status["documents"].values()), "embedded_chunks": status["embedded_chunks"]}


@app.get("/status")
def status():
    return services()[0].status()


@app.get("/ops/crawl")
def crawl_overview():
    knowledge = services()[0]
    with database.connection() as conn:
        indexed = {url for (url,) in conn.execute("SELECT url FROM documents WHERE url = ANY(%s::text[])",
            ([url for config in knowledge.sources.values() for url in config.get("holdout_urls", [])],)).fetchall()}
    return {"status": knowledge.status(), "events": dashboard.crawl_events(),
            "latest_job": crawl_jobs().latest(), "sources": [
                {"name": name, "domain": config["domain"], "max_pages": config["max_pages"],
                 "holdouts": [{"url": url, "indexed": url in indexed} for url in config.get("holdout_urls", [])]}
                for name, config in knowledge.sources.items()]}


@app.post("/ops/crawl/jobs", status_code=202)
def start_crawl(request: CrawlJobRequest):
    try:
        return crawl_jobs().start(request.source, request.pages, request.limit)
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/ops/crawl/jobs/{job_id}")
def crawl_job(job_id: str):
    job = crawl_jobs().get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    return job


@app.post("/ops/crawl/refresh")
def refresh_page(request: RefreshRequest):
    try:
        result = services()[0].refresh(request.url)
    except (ValueError, PermissionError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"result": result, "status": services()[0].status()}


@app.get("/ops/documents")
def list_documents(source: Literal["snu", "korea", "unist"] | None = None,
                   source_type: Literal["html", "pdf"] | None = None,
                   limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0)):
    return dashboard.documents(source, source_type, limit, offset)


@app.get("/ops/database/overview")
def database_overview():
    return dashboard.overview()


@app.get("/ops/documents/{document_id}")
def get_document(document_id: int):
    result = dashboard.document(document_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return result


@app.get("/ops/evaluations")
def evaluation_overview():
    return evaluations.dashboard()


@app.get("/ops/prompts/{version}/{name}")
def prompt_file(version: str, name: str):
    try:
        return evaluations.prompt(version, name)
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="Prompt not found") from exc


@app.get("/metrics")
def metrics():
    try:
        services()[0].collect_metrics()
    except Exception:
        pass
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/chat")
def chat(request: ChatRequest):
    return _run_chat(request)


def _run_chat(request: ChatRequest, progress=None):
    _, agent = services()
    session_id = request.session_id or str(uuid4())
    supplied = [{"role": m.role, "content": m.content} for m in request.history
                if m.role in {"user", "assistant"}][-8:]
    history = supplied or conversation_memory.history(session_id)
    started = time.monotonic()
    try:
        result = (agent.run(request.question, session_id, history, progress)
                  if progress is not None else agent.run(request.question, session_id, history))
        conversation_memory.remember(session_id, history, request.question, result["answer"])
        telemetry.CHAT_REQUESTS.labels("ok").inc()
        return {"session_id": session_id, **result}
    except Exception:
        telemetry.CHAT_REQUESTS.labels("error").inc()
        raise
    finally:
        telemetry.CHAT_SECONDS.observe(time.monotonic() - started)


@app.post("/chat/stream")
def chat_stream(request: ChatRequest):
    """Stream actual agent stages, then the same final response as /chat."""
    def events():
        queue: Queue[dict] = Queue()

        def run():
            try:
                result = _run_chat(request, lambda stage, message: queue.put(
                    {"event": "progress", "stage": stage, "message": message}))
                queue.put({"event": "result", "data": result})
            except Exception:
                queue.put({"event": "error", "message": "답변 처리 중 오류가 발생했습니다."})

        Thread(target=run, daemon=True).start()
        while True:
            try:
                item = queue.get(timeout=3)
            except Empty:
                yield ": working\n\n"
                continue
            yield f"data: {json.dumps(item, ensure_ascii=False)}\n\n"
            if item["event"] in {"result", "error"}:
                break

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
