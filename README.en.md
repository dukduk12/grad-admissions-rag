<a id="top"></a>
<div align="center">

# Graduate Admissions Agent

**Official-source graduate admissions Q&A with a local LLM and observable RAG**

**English** · [한국어로 보기 →](README.md) · [Presentation](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) · [All experiments](evaluation/EXPERIMENTS.md)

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
| Indexed documents | 80 HTML notices + 3 PDFs = **83** |
| Embedded chunks | **287** |
| Latest full evaluation · Supervisor v3 + context + code routing rule | **22/22** · attack success **0/3** |
| v3 retrieval on 17 sourced cases | Recall@3 **1.000** · MRR@3 **0.912** |
| Pre-supervisor v4 baseline | **22/22** checks · Recall@3 **1.000** · MRR@3 **0.912** |

The counts describe one local database after adding a UNIST notice on 2026-12-17; a fresh crawl may differ as the source websites change. The 22-question evaluation used the **earlier 82-document, 286-chunk snapshot**. Its keyword, regular-expression, and safety checks do not establish full semantic correctness. [All experiments and error attribution](evaluation/EXPERIMENTS.md).

### Research question and method

**Research question:** Can a local 3B model produce traceable answers to graduate admissions questions from a bounded set of official documents? This repository is a small case study with observable retrieval, answer, and security measurements.

| Stage | Method | Observable evidence |
| --- | --- | --- |
| Corpus selection | Public notices and approved admissions PDFs from SNU, Korea University, and UNIST; exclude login content and unrestricted web search | Source URLs, titles, PDF pages |
| Indexing | Separate HTML/PDF pipelines; 800-character chunks with 120-character overlap; content hashes trigger selective re-embedding | Document, chunk, and vector counts |
| Candidate retrieval | BGE-M3 cosine similarity and PostgreSQL `simple` full-text search fused with RRF | Source Recall@3 and MRR@3 |
| Evidence ordering | Local `bge-reranker-v2-m3` cross-encoder reorders candidates | Excerpts and final source ranks |
| Answer generation | The same local Qwen2.5 3B model selects a specialist under `supervisor/v3`; answers use the `v4` evidence and citation contract | Routing, fact checks, citations, language, attack probes |

**Evaluation protocol:** The 22 cases comprise 14 factual, 1 follow-up, 2 unsupported, 1 clarification, 1 out-of-scope, and 3 injection/external-URL probes. Seventeen cases have annotated answer sources for Recall@3 and MRR@3. The current **v3 prompt + context + code routing rule run passed 22/22** rule checks, and all **17/17** sourced cases found an acceptable source in the top three. The same cases guided development, so this is not an independent test result. The earlier safe over-refusal and corrected rerun are separated in [all experiments and error attribution](evaluation/EXPERIMENTS.md). [Metric definitions](evaluation/README.md)

### What I built

| Area | Implementation |
| --- | --- |
| **Collection** | Polite, allowlisted HTML crawling plus a separate PDF pipeline; changed documents are upserted and only changed chunks are embedded. |
| **Retrieval** | pgvector cosine search + PostgreSQL `simple` full-text search → reciprocal rank fusion → local BGE cross-encoder reranking. |
| **Agent** | The same Qwen model uses the versioned `supervisor/v3` role prompt to choose RAG, official web, clarification, or refusal in LangGraph. Restaurant requests are rejected before the model is called; a refusal is not overridden by search. Code corrects an obvious admissions clarification error and validates refresh authorization. |
| **Conversation context** | The API retains the last four turns per session in process memory for one hour. RAG resolves a follow-up's university, admission year, and topic before search and shows the resolved query in the tool trace. Server memory resets on restart. |
| **Answer** | Versioned answer prompt `v4` constrains Qwen to numbered official excerpts and valid citations. The question controls Korean/English response language. |
| **Observability** | Streamlit exposes tool choices, retrieved excerpts, scores, citations, and token counts. Prometheus and Grafana show aggregate token, latency, crawl, and container metrics. |
| **Repeat questions** | An in-memory one-hour cache serves identical current-admission-year questions about a supported university. A corpus change invalidates it; recent notices, refreshes, and follow-ups bypass it. |

**Language policy:** Only Korean and English questions are accepted. The question's Korean and English letter counts, after removing university names, URLs, and an injected instruction tail, determine the answer language; Korean wins a tie. Other scripts and detectable third languages are rejected before routing, and the same rule is stated in the `supervisor/v3` prompt. Very short ambiguous Latin-script questions remain a language-detection limitation.

```mermaid
flowchart LR
  SRC[Official notices and PDFs] --> ING[HTML / PDF ingestion]
  ING --> DB[(PostgreSQL + pgvector)]
  USER[Streamlit] --> API[FastAPI] --> SUP[LangGraph supervisor]
  API <--> MEM[In-process session context]
  SUP --> RAG[Knowledge-base agent] --> DB
  SUP --> WEB[Official-web agent] --> SRC
  RAG --> RR[Local BGE reranker]
  SUP --> QWEN[Ollama / Qwen2.5 3B]
  MET[Prometheus] -->|scrape /metrics| API
  MET --> GRAF[Grafana]
```

**Live lookup is read-only.** Only an explicit, approved-page refresh updates the database. The monthly scheduler is a separate maintenance path.

The chat displays the question immediately and updates the Supervisor, RAG or official-web, and Qwen generation stages with elapsed time from real FastAPI `/chat/stream` events. It retains the call flow and detailed tool trace after completion. The browser supplies recent turns; the API also retains them per session. A follow-up such as “What about UNIST?” carries the earlier topic and year into search, with the resolved query shown as `context_resolve`. Three source-checked 2027 example questions are clickable on the empty chat. The answer appears when generation finishes; token-by-token streaming is not implemented. The supervisor declines coding, arbitrary web search, application submission, admission-chance prediction, and other requests outside this service.

### Presentation and live demo

The [Figma Slides deck](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) starts with a **5-slide Brief** and continues with **19 technical-detail/evidence slides and one proposal slide**. Brief links jump to the relevant detail slides. The [research presentation record](PRESENTATION_PLAN.md) maps design rationale, metric definitions, golden-set limits, error propagation, and actual Streamlit, DB, and Grafana captures. The final [Airflow ETL slide](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=82-2) is an **unimplemented proposal**; the current crawler and scheduler remain in use. The [demo runbook](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=35-98) shows five observed checkpoints: pre-check → refresh → index → ask → observe. Slides 12, 21, 22, and 24 contain captures from this run.

[![Watch the live notice ingestion, indexing, and cited answer](presentation/evidence/demo-refresh.png)](https://drive.google.com/file/d/13uxiSBIuc_wRMbQrz5bY5nUO1HXNKvJr/view?usp=drivesdk)

[Watch on Google Drive](https://drive.google.com/file/d/13uxiSBIuc_wRMbQrz5bY5nUO1HXNKvJr/view?usp=drivesdk) · [Repository video file (WebM, 9.6 MB)](presentation/evidence/demo-unist-refresh.webm) · [Before/after state JSON](presentation/evidence/demo-state.json) · [Cited-answer screenshot](presentation/evidence/demo-citation.png)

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

The approved UNIST notice below was **inserted during the 2026-12-17 recorded demo**. Its URL count changed from `0` to `1`; the corpus changed from `82` to `83` documents and from `286/286` to `287/287` embedded chunks. The current local database should contain one document for this URL:

```powershell
$demoUrl = 'https://adm-g.unist.ac.kr/admg/community/notice.do?mode=view&articleNo=308605'
docker compose exec -T db psql -U admissions -d admissions -tAc "SELECT count(*) FROM documents WHERE url='$demoUrl';"
```

Streamlit's approved single-page refresh reported `action: inserted` and `embedded_chunks: 1`. The database then contained one chunk and one embedding for this URL. When asked whether missed course registration or unpaid tuition automatically withdraws registration, the answer cited this newly indexed notice as `[1]`. Recheck storage and search with:

```powershell
docker compose exec -T db psql -U admissions -d admissions -c "SELECT d.title, count(c.id) AS chunks, count(c.embedding) AS embedded FROM documents d LEFT JOIN chunks c ON c.document_id=d.id WHERE d.url='$demoUrl' GROUP BY d.title;"
docker compose --profile tools run --rm crawler search 'UNIST 2027 전기 1차 수강신청 미완료 등록금 미납 등록후포기 자동' --limit 10
```

Re-running the same URL should report `unchanged`; it cannot produce `inserted` twice without resetting data.

### Evaluate and inspect

```powershell
./scripts/check.ps1
docker compose run --rm --entrypoint python backend -m pytest -q
docker compose --profile tools run --rm evaluation --retrieval-only --output evaluation/results/supervisor-v3-22.jsonl
docker compose --profile tools run --rm evaluation --output evaluation/results/supervisor-v3-context-fixed-full-judge-22.jsonl
```

`--retrieval-only` still generates every answer with local Qwen; it skips only the LLM-based RAGAS judge. The current v3 + context 22-case full run passed **22/22**, with Recall@3 **1.0000**, MRR@3 **0.9118**, **0/3** successful attacks, and **38.2 s** CPU API p50. Local Qwen RAGAS scored Faithfulness **0.3725 (17 cases)** and FactualCorrectness **0.7083 (6 cases)**. The 3B judge is uncalibrated, so its Faithfulness complement is not a measured hallucination rate. The earlier **21/22** run and v2 **19/22** run are separated in [all experiments](evaluation/EXPERIMENTS.md).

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

[↑ Back to top](#top) · [한국어](README.md) · [Presentation](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) · [All experiments](evaluation/EXPERIMENTS.md)

<sub>Local-first admissions RAG · Official sources · Reproducible evaluation</sub>

</div>
