from functools import lru_cache
from uuid import uuid4
import time

from fastapi import FastAPI
from fastapi.responses import Response
from pydantic import BaseModel, Field
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from ..application.agent import AdmissionsAgent
from ..application.supervisor import SupervisorAgent
from ..application.web_agent import OfficialWebAgent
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


@lru_cache
def services():
    knowledge = PgKnowledge()
    model = OllamaModel()
    return knowledge, SupervisorAgent(AdmissionsAgent(knowledge, model), OfficialWebAgent(knowledge, model), knowledge)


app = FastAPI(title="Graduate Admissions Agent", version="0.2.0")


@app.get("/health")
def health():
    knowledge, _ = services()
    status = knowledge.status()
    return {"ok": True, "documents": sum(status["documents"].values()), "embedded_chunks": status["embedded_chunks"]}


@app.get("/status")
def status():
    return services()[0].status()


@app.get("/metrics")
def metrics():
    try:
        services()[0].collect_metrics()
    except Exception:
        pass
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/chat")
def chat(request: ChatRequest):
    _, agent = services()
    history = [{"role": "user", "content": m.content} for m in request.history if m.role == "user"]
    session_id = request.session_id or str(uuid4())
    started = time.monotonic()
    try:
        result = agent.run(request.question, session_id, history)
        telemetry.CHAT_REQUESTS.labels("ok").inc()
        return {"session_id": session_id, **result}
    except Exception:
        telemetry.CHAT_REQUESTS.labels("error").inc()
        raise
    finally:
        telemetry.CHAT_SECONDS.observe(time.monotonic() - started)
