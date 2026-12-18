# Graduate Admissions Agent

Ask in Korean or English about graduate admissions, degree intake and computer science labs at **Seoul National University (SNU)**, **Korea University** and **UNIST**. LangGraph chooses an evidence source. Local Qwen and validation rules produce the response.

[한국어](README.md) · [Presentation: five-slide brief + detail](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) · [Experiments](evaluation/EXPERIMENTS.md) · [Design and demo evidence](PRESENTATION_PLAN.md)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white) ![LangGraph](https://img.shields.io/badge/LangGraph-Agent-243E46) ![Qwen](https://img.shields.io/badge/Qwen2.5-3B-6C4DFF) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL%20%2B%20pgvector-Index-4169E1?logo=postgresql&logoColor=white) ![Streamlit](https://img.shields.io/badge/Streamlit-UI-FF4B4B?logo=streamlit&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white) ![Grafana](https://img.shields.io/badge/Grafana-Monitoring-F46800?logo=grafana&logoColor=white)

## Recorded end-to-end demo

Type `/` in the chat box to filter sample questions. Use the arrow keys and Enter to insert a draft, then edit it and press Enter again to send. [Retrieval and evaluation walkthrough (Korean)](evaluation/RETRIEVAL_GUIDE.md)

[![One-page UNIST notice ingestion](presentation/evidence/demo-refresh.png)](https://drive.google.com/file/d/13uxiSBIuc_wRMbQrz5bY5nUO1HXNKvJr/view?usp=drivesdk)

[Watch MP4 on Drive](https://drive.google.com/file/d/13uxiSBIuc_wRMbQrz5bY5nUO1HXNKvJr/view?usp=drivesdk) · [Repository MP4](presentation/evidence/demo-unist-refresh.mp4) · [Before/after counts](presentation/evidence/demo-state.json) · [Cited answer](presentation/evidence/demo-citation.png)

On 2026-12-17, one approved UNIST notice was inserted. That URL went from **0→1** document; the corpus went from **82→83** documents and **286/286→287/287** embedded chunks. The following answer cited the new notice as `[1]`. [Demo steps and capture provenance](PRESENTATION_PLAN.md)

> The Drive video is available to **anyone with the link as a viewer**. The MP4 opened and played from the README link. The repository copy requires access to this private repository.

## Architecture and measured state

| Component | Current implementation |
| --- | --- |
| Admissions index | SNU 22 · Korea University 40 · UNIST 22. The index covers 80 HTML pages and 4 PDFs with **363/363 chunks embedded**. |
| Separate lookups | The 19 reviewed profile records and cached CS directories are separate from the 84 indexed documents. |
| Local models | Ollama `qwen2.5:3b` for generation; `bge-m3` for embeddings |
| Retrieval | pgvector cosine + PostgreSQL full-text search → RRF → local BGE reranker |
| Agent | LangGraph supervisor selects university profiles, RAG, approved official web, clarification, or refusal; UI shows tool reasons |
| Answer | Official URL, PDF page where relevant, excerpt, and numbered citations; unsupported facts are marked unverified |

```mermaid
flowchart LR
  SRC[Official notices · PDFs] --> ETL[HTML/PDF ingestion · chunks · BGE-M3]
  ETL --> DB[(PostgreSQL + pgvector)]
  UI[Streamlit] --> API[FastAPI] --> SUP[LangGraph supervisor]
  SUP --> PROGRAMS[Degree tables] --> DB
  WEB --> DIRECTORY[CS directories and lab notices]
  SUP --> PROFILE[University profile] --> DB
  SUP --> RAG[Hybrid search + RRF] --> DB
  RAG --> RR[BGE reranker] --> WIN[Same document ±1 chunk] --> Q[Ollama / Qwen2.5 3B]
  WEB --> CHECK[KU application checklist]
  RAG --> DATES[Verified schedules and PDF checklists] --> DB
  SUP --> WEB[Approved official web] --> SRC
  WEB --> Q
  SUP --> CL[Clarify / reject out of scope]
  API --> MET[Prometheus] --> G[Grafana]
```

### From collection to answer

1. **Ingest and index.** Extract the article body from HTML and read PDFs page by page. Store the URL, title and collection date. Embed new documents and documents whose content hash changed. The initial 800-character chunks and 120-character overlap aim to preserve sentences at boundaries.
2. **Route.** LangGraph separates tool selection, execution and evidence checks so failures can be traced to a step. The supervisor combines rules with local Qwen, asks for missing constraints and declines out-of-scope requests.
3. **Retrieve and generate.** Keyword search captures exact names, while vector search handles paraphrases. RRF combines the rankings before reranking and sending evidence to Qwen. The 3B model fits the laptop CPU setup. Model sizes were not benchmarked against each other.
4. **Read structured facts.** Some schedules and checklists use verified values and fixed wording to preserve table conditions. These paths bypass final Qwen generation.

English university names and abbreviations map to Korean index terms. Korean and English letter counts determine the response language. Unsupported languages are declined. [Versioned prompts](backend/config/prompts/) cover supervisor `v3` and answer `v4`.

For all three universities, hybrid retrieval fetches the preceding and following chunks in one batch after ranking. Each excerpt keeps the full ranked passage and up to 1,100 characters in total after removing overlap. Streamlit shows the ranked chunk, included neighbors and PDF pages. Verified schedules and official checklist lookups use separate paths.

For conversational context, Streamlit sends recent questions and answers to the API, and the backend keeps the last four turns in process memory for up to one hour after the last exchange. Restarting the backend clears this memory. Full chat history is not stored in PostgreSQL. `agent_events` retains operational tool names, outcomes, and durations while raw question fields are removed. “Which university did I ask about earlier?” scans recent **user questions** for the last named school. “What did I ask earlier?” returns the previous user question, including one the bot declined as out of scope.

The supervisor resolves school, topic, campus and comparison intent from the question and recent user turns. It can carry a topic across “What about Korea University?” and “Compare both schools.” Admission schedules use the existing retrieval path. Distance queries and admission predictions are declined.

The supervisor resolves school aliases before routing, including SNU, KU (Korea University in this service) and the full English name of UNIST. It asks for clarification on ambiguous names such as 울대. Try “What documents do I need for UNIST Spring 2027 first round?” → “Is TOEIC required?” → “What about the second round?” in one session.

### University profiles and evidence

- At service initialization, 19 [reviewed bilingual records](backend/config/profiles.yaml) sync to PostgreSQL `university_profiles`. Addresses, education goals, vision, student qualities, research overviews and admissions contacts retain their sources. University goals cannot establish graduate selection criteria.
- Direct lookups return reviewed text. [Qwen](backend/config/prompts/profile/v1/) classifies indirect requests and selects phrases for comparisons or summaries. Unverified phrases are discarded. Scholarships, housing and program lists use topic-filtered hybrid retrieval.
- After reviewing the original pages, edit the YAML and review dates and run `docker compose up -d --build backend`. Content hashes and review dates invalidate cached summaries. Research and contacts expire after 31 days, other entries after 183. The system does not watch the original pages automatically.
- [30 API scenarios](evaluation/PROFILE_RESULTS.md) run with `python -X utf8 evaluation/profile_smoke.py`. These route, phrase, source and citation checks are separate from the admissions evaluation.

Code determines whether a question is Korean or English, so Qwen cannot reject a clear admissions question by mislabeling its language. A bare `UNIST?` asks for the missing intake; a 2027 UNIST spring application-date question cites both first- and second-round windows from the indexed official PDFs.

Try `When is the 2027 spring graduate application period for Seoul National University?` A bare `Seoul National University graduate admissions?` is recognized as SNU and asks for the missing year and topic.

### Which information is live?

| Request | Retrieval scope |
| --- | --- |
| Application documents and English scores | `check_application_requirements` verifies PDF hashes and table fields for SNU (Spring 2026 and 2027) and UNIST (both Spring 2027 rounds). Korea University uses its [official HTML table](https://graduate.korea.ac.kr/matriculate/koreans_n.html) for Spring 2027 domestic entry with a one-hour cache. Responses use reviewed wording and identify the intake and sources. |
| Latest admissions notices | `search_official_web` reads up to two relevant notices from the first page of the selected school's admissions board without changing the index. |
| Refresh a specific notice | `refresh_official_page` fetches one approved URL and indexes changes. |
| Faculty and labs | `search_faculty` and `search_labs` use the CS directories at [SNU](https://cse.snu.ac.kr/ko/people/faculty), [Korea University](https://cs.korea.ac.kr/cs/intro/fulltime_faculty.do) and [UNIST](https://cse.unist.ac.kr/cse/people/people.do). The PostgreSQL cache lasts 24 hours. Include “refresh” to bypass it. |
| Lab openings | `search_lab_notices` checks first-page department notice titles for matching names and student recruitment. Verify deadlines and availability in the original announcement. |
| Graduate intake | `search_programs` reads indexed SNU spring 2026 and 2027 general graduate quotas and UNIST spring 2027 rounds 1 and 2 funding marks by degree. Ambiguous merged rows are excluded. |

Try “Which SNU professors work on NLP?” followed by “What about Korea University?” Results are capped at eight per school or four per school for comparisons. Qwen selects comparison keywords from source phrases. Private contacts and reputation requests are declined. Official business emails require a named individual. UNIST links to profiles under its [email collection restrictions](https://www.unist.ac.kr/unist/etc/email.do).

When a single-school index search returns zero hits or a degree table is missing, the agent checks approved admission notices once. Korea University's guide download path restricts automated collection. Unverified openings remain unknown. Run the [additional API evaluation](evaluation/DISCOVERY_RESULTS.md) with `python -X utf8 evaluation/discovery_smoke.py`.

## Run locally

Use Docker Desktop and PowerShell from the repository root. Initial model downloads and indexing take time.

```powershell
Copy-Item .env.example .env
docker compose up -d --build db ollama reranker backend frontend prometheus grafana
docker compose exec -T ollama ollama pull bge-m3
docker compose exec -T ollama ollama pull qwen2.5:3b
docker compose --profile tools run --rm crawler crawl --source all --pages 7
docker compose --profile tools run --rm crawler embed
docker compose --profile tools run --rm pdf_ingest ingest
./scripts/check.ps1
```

| UI | Address |
| --- | --- |
| Chat, collection, DB, evaluation | http://localhost:8501 |
| API docs | http://localhost:8000/docs |
| Grafana | http://localhost:3000 |

The development default for Grafana is `admin` / `local_dev_only`; set `GRAFANA_ADMIN_PASSWORD` in `.env` to change it. An existing Grafana volume may retain an earlier password despite environment changes. Use `docker compose down` to keep DB and model volumes; `down -v` removes them.

### Check an incremental update

In **Collection → Approved single-page refresh**, submit an official URL to index only its changes. Refreshing the already recorded UNIST URL reports `unchanged`. Inspect its stored chunk and vector with:

```powershell
$demoUrl = 'https://adm-g.unist.ac.kr/admg/community/notice.do?mode=view&articleNo=308605'
docker compose exec -T db psql -U admissions -d admissions -c "SELECT d.title, count(c.id) AS chunks, count(c.embedding) AS embedded FROM documents d LEFT JOIN chunks c ON c.document_id=d.id WHERE d.url='$demoUrl' GROUP BY d.title;"
docker compose --profile tools run --rm crawler search 'UNIST 2027 전기 1차 등록후포기 자동' --limit 10
```

## Evaluation and monitoring

| Test suite | Passed | Coverage |
| --- | ---: | --- |
| Automated tests | 176/176 | Neighbor expansion across three schools, PDF page references, checklist follow-ups, guardrails and degree tables |
| [University profiles](evaluation/PROFILE_RESULTS.md) | 30/30 | Bilingual responses, school comparisons and follow-ups |
| [Faculty, labs and programs](evaluation/DISCOVERY_RESULTS.md) | 30/30 | Live queries, citations, web fallback and abstention |

The latest sequential run of the 30 faculty, lab and program cases measured **35.5 ms median** and **2,784 ms p95**. Cached responses and direct lookups make this a poor estimate of general RAG generation time. The [schedule and refusal log](evaluation/USER_SCENARIOS.md) documents earlier failures and targeted retests.

An **identical, self-contained question** about the current admission year and a named university can reuse an answer with a valid citation from the in-process cache within the same session. Context-dependent questions and latest-notice requests bypass it. In one live repeat, the first answer took **22.7 s** and the cache hit took **under 0.1 s**; this is a single repeated-question observation. It does not speed up new CPU-generated answers.

Before neighbor expansion, the repeatedly used 22-case development regression set passed **22/22** rule checks. For 17 cases with annotated source URLs, Recall@3 was **1.000** and MRR@3 was **0.912**; attack success was **0/3**. These numbers came from the **pre-demo 82-document, 286-chunk snapshot** and do not establish independent semantic accuracy. Local-Qwen RAGAS judgments, failures, and error propagation are detailed in [all experiments](evaluation/EXPERIMENTS.md).

```powershell
docker compose run --rm --entrypoint python backend -m pytest -q
docker compose --profile tools run --rm evaluation --output evaluation/results/supervisor-v3-context-fixed-full-judge-22.jsonl
```

Grafana now shows **seven LLM-focused panels**: chat outcomes, end-to-end p95 latency, Ollama prompt and response tokens, Ollama p95 latency by phase, Ollama call outcomes, agent tool calls, and reported Ollama VRAM allocation. Cumulative panels show values **since the backend restarted**, so sparse demo traffic remains visible. Document, chunk, crawl, and container CPU/memory metrics remain available from Prometheus `/metrics`. Use Streamlit's **DB view** for index state and **internal steps** for per-question evidence, scores, and routing.

![Seven live Grafana LLM panels after a real question](presentation/evidence/grafana-llm-7-live.png)

Captured on 2026-12-18 after asking when SNU's 2027 spring graduate application window opens. The response had one completed chat, three sources, and four tool steps. Ollama recorded **755+2,830 input** and **17+62 output** tokens across supervisor and answer phases, one call per phase, and one call for each of four agent steps. The API took **71.8 s**. Grafana's **78 s p95** is a histogram bucket estimate from **one response**, not a general latency estimate. VRAM `0 B` means no GPU allocation was measured in this run.

## Repository and limits

| Path | Purpose |
| --- | --- |
| [`backend/`](backend/) | FastAPI, ingestion/indexing, LangGraph, retrieval, prompts |
| [`frontend/`](frontend/) | Streamlit chat and operations UI |
| [`reranker/`](reranker/) | Local cross-encoder |
| [`ops/`](ops/) | Prometheus and Grafana configuration |
| [`evaluation/`](evaluation/) · [`tests/`](tests/) | Regression cases, RAGAS, unit tests |

The collector enforces domain/path allowlists, `robots.txt`, request delays, retries, and content-hash deduplication. Scanned-PDF OCR and arbitrary web search are unsupported. A monthly scheduler exists as a Compose service but was not started for this demo; start it with `docker compose up -d scheduler` when needed. The [Airflow ETL split](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=82-2) is an **unimplemented proposal**. A clean-volume installation and Zoom screen-share rehearsal remain to be checked.
