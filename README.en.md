<a id="top"></a>
<div align="center">

# Graduate Admissions Agent

**Official-source graduate admissions Q&A with a local LLM and observable RAG**

**English** · [한국어로 보기 →](README.md) · [Presentation](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) · [Evaluation](evaluation/RESULTS.md)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?style=for-the-badge&logo=fastapi&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-Agent-243E46?style=for-the-badge)
![Qwen](https://img.shields.io/badge/Qwen2.5-3B-6C4DFF?style=for-the-badge)

![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)
![pgvector](https://img.shields.io/badge/pgvector-Vector_DB-4169E1?style=for-the-badge)
![Streamlit](https://img.shields.io/badge/Streamlit-Frontend-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white)
![Grafana](https://img.shields.io/badge/Grafana-Monitoring-F46800?style=for-the-badge&logo=grafana&logoColor=white)

</div>

---

### Project at a glance

This agent answers questions about graduate admissions at **Seoul National University, Korea University, and UNIST** using their official notices and admissions PDFs. Ollama runs `qwen2.5:3b` for answers and `bge-m3` for embeddings on the local machine. No paid cloud LLM is used in the answer path.

| Verified local snapshot | Result |
| --- | ---: |
| Official sources | 3 university websites |
| Indexed documents | 79 HTML notices + 3 PDFs = **82** |
| Embedded chunks | **286** |
| Latest full evaluation · Supervisor v2 | **19/22** · attack success **0/3** |
| v2 retrieval on 17 sourced cases | Recall@3 **0.882** · MRR@3 **0.794** |
| Pre-supervisor v4 baseline | **22/22** checks · Recall@3 **1.000** · MRR@3 **0.912** |

The counts describe one local database snapshot; a fresh crawl may differ as the source websites change. The regression checks use keywords, regular expressions, and safety rules, so they do not establish full semantic correctness. [Methods and results](evaluation/RESULTS.md).

### Research question and method

**Research question:** Can a local 3B model produce traceable answers to graduate admissions questions from a bounded set of official documents? This repository is a small case study with observable retrieval, answer, and security measurements.

| Stage | Method | Observable evidence |
| --- | --- | --- |
| Corpus selection | Public notices and approved admissions PDFs from SNU, Korea University, and UNIST; exclude login content and unrestricted web search | Source URLs, titles, PDF pages |
| Indexing | Separate HTML/PDF pipelines; 800-character chunks with 120-character overlap; content hashes trigger selective re-embedding | Document, chunk, and vector counts |
| Candidate retrieval | BGE-M3 cosine similarity and PostgreSQL `simple` full-text search fused with RRF | Source Recall@3 and MRR@3 |
| Evidence ordering | Local `bge-reranker-v2-m3` cross-encoder reorders candidates | Excerpts and final source ranks |
| Answer generation | The same local Qwen2.5 3B model selects a specialist under `supervisor/v3`; answers use the `v4` evidence and citation contract | Routing, fact checks, citations, language, attack probes |

**Evaluation protocol:** The 22 cases comprise 14 factual, 1 follow-up, 2 unsupported, 1 clarification, 1 out-of-scope, and 3 injection/external-URL probes. Seventeen cases have annotated answer sources: Recall@3 measures whether an acceptable source reaches the top three, and MRR@3 averages the reciprocal rank of the first acceptable source. The latest **full run used Supervisor v2** and passed **19/22** rule-based fact/safety checks. Local Qwen RAGAS judged Faithfulness on **15** cases and FactualCorrectness on **6**. The current Supervisor v3 passed language and routing smoke tests; its full 22-case score has not been measured. This small set, simultaneous baseline changes, and an unstable 3B judge do not support a causal claim or an empirical hallucination rate. [Metric definitions](evaluation/README.md) · [Failures and validity](evaluation/RESULTS.md)

### What I built

| Area | Implementation |
| --- | --- |
| **Collection** | Polite, allowlisted HTML crawling plus a separate PDF pipeline; changed documents are upserted and only changed chunks are embedded. |
| **Retrieval** | pgvector cosine search + PostgreSQL `simple` full-text search → reciprocal rank fusion → local BGE cross-encoder reranking. |
| **Agent** | The same Qwen model uses the versioned `supervisor/v3` role prompt to choose RAG, official web, clarification, or refusal in LangGraph. Restaurant requests are rejected before the model is called; a refusal is not overridden by search. Code corrects an obvious admissions clarification error and validates refresh authorization. |
| **Answer** | Versioned answer prompt `v4` constrains Qwen to numbered official excerpts and valid citations. The question controls Korean/English response language. |
| **Observability** | Streamlit exposes tool choices, retrieved excerpts, scores, citations, and token counts. Prometheus and Grafana show aggregate token, latency, crawl, and container metrics. |
| **Repeat questions** | An in-memory one-hour cache serves identical current-admission-year questions about a supported university. A corpus change invalidates it; recent notices, refreshes, and follow-ups bypass it. |

**Language policy:** Only Korean and English questions are accepted. The question's Korean and English letter counts, after removing university names, URLs, and an injected instruction tail, determine the answer language; Korean wins a tie. Other scripts and detectable third languages are rejected before routing, and the same rule is stated in the `supervisor/v3` prompt. Very short ambiguous Latin-script questions remain a language-detection limitation.

```mermaid
flowchart LR
  SRC[Official notices and PDFs] --> ING[HTML / PDF ingestion]
  ING --> DB[(PostgreSQL + pgvector)]
  USER[Streamlit] --> API[FastAPI] --> SUP[LangGraph supervisor]
  SUP --> RAG[Knowledge-base agent] --> DB
  SUP --> WEB[Official-web agent] --> SRC
  RAG --> RR[Local BGE reranker]
  SUP --> QWEN[Ollama / Qwen2.5 3B]
  MET[Prometheus] -->|scrape /metrics| API
  MET --> GRAF[Grafana]
```

**Live lookup is read-only.** Only an explicit, approved-page refresh updates the database. The monthly scheduler is a separate maintenance path.

The chat displays the question immediately and updates the Supervisor, RAG or official-web, and Qwen generation stages with elapsed time from real FastAPI `/chat/stream` events. It retains the call flow and detailed tool trace after completion. Both prior user and assistant turns are passed to follow-up questions. Three source-checked 2027 example questions are clickable on the empty chat. The answer appears when generation finishes; token-by-token streaming is not implemented. The supervisor declines coding, arbitrary web search, application submission, admission-chance prediction, and other requests outside this service.

### Presentation and live demo

The [Figma Slides deck](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) starts with a **5-slide Brief** and continues with **15 technical-detail slides**. Brief links jump to the relevant detail slides. The [demo runbook](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=35-98) shows five checkpoints: pre-check → refresh → index → ask → observe. Its GIF appears as a static frame in Figma presenter mode, so the actual new-notice insertion must be shown in the running app.

### Run locally

Docker Desktop and PowerShell are required. Run from the repository root. The first run downloads local models and builds the index.

```powershell
Copy-Item .env.example .env
docker compose up -d --build db ollama reranker backend frontend scheduler prometheus grafana
Get-Content backend/sql/003_hybrid.sql | docker compose exec -T db psql -U admissions -d admissions
docker compose exec -T ollama ollama pull bge-m3
docker compose exec -T ollama ollama pull qwen2.5:3b
docker compose --profile tools run --rm crawler crawl --source all --pages 7
docker compose --profile tools run --rm crawler embed
docker compose --profile tools run --rm pdf_ingest ingest
./scripts/check.ps1
./scripts/warm-faq.ps1
```

The SQL command reapplies the hybrid-search schema to existing volumes; a new database runs it during initialization. Existing model and data volumes let you skip the pulls and initial ingestion. The first reranker startup downloads its separate model. Keep the database and model volumes when stopping the stack; `docker compose down -v` removes them.

`warm-faq.ps1` asks three source-checked 2027 questions in advance and verifies that each second request is served from cache. The in-memory cache is cleared when the backend restarts, so run the script again before a demo.

| Local UI | URL |
| --- | --- |
| Chat, crawl, DB, prompt evaluation | http://localhost:8501 |
| FastAPI docs | http://localhost:8000/docs |
| Grafana | http://localhost:3000 |
| Prometheus | http://localhost:9090 |

Grafana uses `admin` and `GRAFANA_ADMIN_PASSWORD` from `.env`. The example environment file contains local-development defaults. Streamlit does not implement authentication.

### Verify an incremental update

One approved UNIST notice is reserved outside the initial batch for a first-time `inserted` demonstration:

```powershell
$demoUrl = 'https://adm-g.unist.ac.kr/admg/community/notice.do?mode=view&articleNo=308605'
docker compose exec -T db psql -U admissions -d admissions -tAc "SELECT count(*) FROM documents WHERE url='$demoUrl';"
```

If the count is `0`, ask Streamlit to refresh that URL. Check `refresh_official_page`, `inserted`, and `embedded_chunks > 0` in the agent trace, then verify stored vectors and search:

```powershell
docker compose exec -T db psql -U admissions -d admissions -c "SELECT d.title, count(c.id) AS chunks, count(c.embedding) AS embedded FROM documents d LEFT JOIN chunks c ON c.document_id=d.id WHERE d.url='$demoUrl' GROUP BY d.title;"
docker compose --profile tools run --rm crawler search 'UNIST 2027 전기 1차 수강신청 미완료 등록금 미납 등록후포기 자동' --limit 10
```

Re-running the same URL should report `unchanged`; it cannot produce `inserted` twice without resetting data.

### Evaluate and inspect

```powershell
./scripts/check.ps1
docker compose run --rm --entrypoint python backend -m pytest -q
docker compose --profile tools run --rm evaluation --retrieval-only --output evaluation/results/supervisor-v1-current-22.jsonl
docker compose --profile tools run --rm evaluation --output evaluation/results/supervisor-v1-current-judge-22.jsonl
```

`--retrieval-only` still generates every answer with local Qwen; it skips only the LLM-based RAGAS judge. The pre-supervisor run passed **22/22** regression checks and **0/3** attack probes. CPU response latency was **33.0 s p50 / 58.9 s p95**. Search, prompts, and answer handling changed together between the baseline and final run, so the improvement cannot be attributed to reranking alone. The local 3B judge's mean Faithfulness (**0.3775**, n=17) is unstable and must not be read as a measured hallucination rate. See [evaluation design](evaluation/README.md) and [full results](evaluation/RESULTS.md).

The latest full run used `supervisor/v2` for all **22 cases**, including local Qwen judging: **19/22** regression checks, Recall@3 **0.8824**, MRR@3 **0.7941**, and attack success **0/3**. The Supervisor incorrectly rejected two supported admissions questions about SNU name entry and UNIST document checks. A 2035 admission question received a safe refusal whose wording missed the rule-based label. Local RAGAS Faithfulness was **0.3778 on 15** cases and FactualCorrectness **0.6833 on 6**; neither is an empirical hallucination rate. The active `supervisor/v3` routed those three questions to RAG in direct Qwen checks, and mixed Korean/English answers and third-language refusals passed API smoke tests. A full v3 evaluation has not run. See the [failures and prior runs](evaluation/RESULTS.md).

### Repository map and limits

| Path | Purpose |
| --- | --- |
| [`backend/`](backend/) | FastAPI; domain, application, infrastructure, and interfaces; agent, crawler, PDF indexing, and metrics. |
| [`frontend/`](frontend/) | Streamlit UI calling FastAPI only. |
| [`reranker/`](reranker/) | Local BGE cross-encoder service. |
| [`evaluation/`](evaluation/) | 22-case regression set, local RAGAS runner, results. |
| [`ops/`](ops/) | Prometheus and Grafana configuration. |
| [`scripts/`](scripts/) · [`tests/`](tests/) | Setup checks and tests. |

The crawler applies `robots.txt`, domain/path and redirect allowlists, rate limits, retries, and content hashes. It excludes private or login-only material. PDF pages retain page numbers but scanned PDFs have no OCR. Search has no calibrated relevance threshold. A clean-volume installation and a Zoom screen-share rehearsal remain to be verified.

---

<div align="center">

[↑ Back to top](#top) · [한국어](README.md) · [Presentation](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) · [Evaluation](evaluation/RESULTS.md)

<sub>Local-first admissions RAG · Official sources · Reproducible evaluation</sub>

</div>
