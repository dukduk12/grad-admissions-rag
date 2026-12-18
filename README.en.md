# Graduate Admissions Agent

Ask in Korean or English about graduate admissions, degree intake and computer science labs at **Seoul National University (SNU)**, **Korea University** and **UNIST**. LangGraph chooses an evidence source. Local Qwen and validation rules produce the response.

[한국어](README.md) · [Presentation: five-slide brief + detail](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) · [Experiments](evaluation/EXPERIMENTS.md) · [Design and demo evidence](PRESENTATION_PLAN.md)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white) ![LangGraph](https://img.shields.io/badge/LangGraph-Agent-243E46) ![Qwen](https://img.shields.io/badge/Qwen2.5-3B-6C4DFF) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL%20%2B%20pgvector-Index-4169E1?logo=postgresql&logoColor=white) ![Streamlit](https://img.shields.io/badge/Streamlit-UI-FF4B4B?logo=streamlit&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white) ![Grafana](https://img.shields.io/badge/Grafana-Monitoring-F46800?logo=grafana&logoColor=white)

**84 documents · 363/363 chunks embedded · 176 automated tests passed**

[Run locally](#run-locally) · [Ingestion](#collection-and-indexing) · [Retrieval](#retrieval-and-reranking) · [Agent](#agent-and-session-memory) · [Security](#security-and-evidence-checks) · [Evaluation](#evaluation-methods-and-results) · [Monitoring](#prometheus-and-grafana)

## Run locally

Use Docker Desktop and PowerShell from the repository root. Initial model downloads and indexing take time.

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
docker compose up -d --build db ollama reranker backend frontend prometheus grafana scheduler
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

The scheduler checks notices and approved PDFs at 03:00 KST on the first day of each month. The verification script checks that the scheduler is running.

## Recorded end-to-end demo

Type `/` in the chat box to filter sample questions. Use the arrow keys and Enter to insert a draft, then edit it and press Enter again to send. [Retrieval and evaluation walkthrough (Korean)](evaluation/RETRIEVAL_GUIDE.md)

[![One-page UNIST notice ingestion](presentation/evidence/demo-refresh.png)](https://drive.google.com/file/d/13uxiSBIuc_wRMbQrz5bY5nUO1HXNKvJr/view?usp=drivesdk)

[Watch MP4 on Drive](https://drive.google.com/file/d/13uxiSBIuc_wRMbQrz5bY5nUO1HXNKvJr/view?usp=drivesdk) · [Repository MP4](presentation/evidence/demo-unist-refresh.mp4) · [Before/after counts](presentation/evidence/demo-state.json) · [Cited answer](presentation/evidence/demo-citation.png)

<details>
<summary>Recorded index changes and reproduction commands</summary>

On 2026-12-17, one approved UNIST notice was inserted. That URL went from **0→1** document; the corpus went from **82→83** documents and **286/286→287/287** embedded chunks. The following answer cited the new notice as `[1]`. [Demo steps and capture provenance](PRESENTATION_PLAN.md)

> The Drive video is available to **anyone with the link as a viewer**. The MP4 opened and played from the README link. The repository copy requires access to this private repository.

### Check an incremental update

In **Collection → Approved single-page refresh**, submit an official URL to index only its changes. Refreshing the already recorded UNIST URL reports `unchanged`. Inspect its stored chunk and vector with:

```powershell
$demoUrl = 'https://adm-g.unist.ac.kr/admg/community/notice.do?mode=view&articleNo=308605'
docker compose exec -T db psql -U admissions -d admissions -c "SELECT d.title, count(c.id) AS chunks, count(c.embedding) AS embedded FROM documents d LEFT JOIN chunks c ON c.document_id=d.id WHERE d.url='$demoUrl' GROUP BY d.title;"
docker compose --profile tools run --rm crawler search 'UNIST 2027 전기 1차 등록후포기 자동' --limit 10
```

</details>

## System architecture

```mermaid
flowchart TB
  subgraph DC[Docker Compose]
    UI[Streamlit] --> API[FastAPI] --> S[LangGraph Supervisor]
    S --> K[Knowledge worker]
    S --> W[Official web worker]
    S --> P[Profiles and degree tables]
    S --> C[Recall, clarify or decline]
    K --> R[Hybrid search and RRF] --> B[BGE reranker] --> N[Neighbor expansion] --> Q[Ollama · Qwen2.5 3B]
    K --> T[Schedules and PDF checklists]
    W --> Q
    W --> H[KU checklist and CS directories]
    I[Manual or monthly ingestion] --> E[HTML and PDF extraction] --> M[BGE-M3] --> D[(PostgreSQL + pgvector)]
    D --> R
    D --> P
    D --> T
    API -. metrics .-> A[Prometheus] --> G[Grafana]
  end
  U[Approved university sites] --> I
  W --> U
```

## Collection and indexing

| Official board | Documents | Chunks | HTML content selector |
| --- | ---: | ---: | --- |
| [SNU](https://admission.snu.ac.kr/graduate/general/notice) | 22 | 174 | `.board-view .view .content-wrap .content` |
| [Korea University](https://graduate.korea.ac.kr/community/notice.html?cate%5B%5D=1) | 40 | 47 | `.board_view .contents_info` |
| [UNIST](https://adm-g.unist.ac.kr/admg/community/notice.do) | 22 | 142 | `.bn-view-common01 .b-content-box .fr-view` |

The local index on 2026-12-18 contained 80 HTML pages and four PDFs. The 19 profile records and cached faculty directories are separate.

### HTML collection and change detection

```mermaid
flowchart TD
  S["Manual or monthly batch"] --> L["Paginate each official board"]
  L --> U["Canonicalize URLs and skip duplicates and demo holdouts"]
  U --> H["Extract the notice body"]
  R["Approved single-page refresh"] --> H
  H --> V{"Valid title and body?"}
  V -->|No| X["Log the skip reason"]
  V -->|Yes| D{"Compare URL and SHA-256"}
  D -->|Unchanged| K["Keep existing vectors"]
  D -->|Duplicate at the same university| K
  D -->|New or changed| W["Upsert and chunk this document only"]
  W --> E["BGE-M3 embeddings → pgvector"]
```

| School | Pagination and configured cap | Article identifier |
| --- | --- | --- |
| SNU | Page number, up to 3 pages | `md=v` and `bbsidx` |
| Korea University | Preserve the admissions category, up to 7 pages | `no` on `notice_view.html` |
| UNIST | Offset increments of 10, up to 20 pages | `mode=view` and `articleNo` |

The smaller of the [configured cap](backend/config/sources.yaml) and the requested limit applies. The setup example uses `--pages 7`, so UNIST also stops at seven pages. An empty listing or listing error stops pagination for that school. An article error is logged and collection continues with the next URL.

- **Requests.** The collector identifies the bot and waits 2.5 seconds per host by default. Connection errors, timeouts, HTTP 429 and selected 5xx responses allow up to four attempts including the first.
- **Extraction.** BeautifulSoup uses the selectors above, then tries `main` and `#content`. It removes scripts, styles, navigation, footers, forms and sharing controls. Articles need a relevant title and at least 80 characters of body text. Korea University titles must also start with `[입학]`.
- **Persistence.** Store URL, title, collection time and available publication date, year and semester. Hash the title and cleaned text. Replace only the affected document’s chunks on change. Manual refresh can ingest a demo URL reserved from batch collection.

[Collector](backend/admissions/infrastructure/scraper.py) · [Batch and error handling](backend/admissions/infrastructure/collection.py) · [Deduplication and storage](backend/admissions/infrastructure/database.py)

### PDF admission guides

```mermaid
flowchart LR
  M["Manifest and parent notice"] --> F["Download and validate"]
  F --> P["Extract pages with PyMuPDF"]
  P --> T{"Enough text?"}
  T -->|No| X["Stop for OCR review"]
  T -->|Yes| C["Chunk by original page"]
  C --> B["Embed up to 8 at a time"]
  B --> I["Cite the PDF page"]
```

1. The [manifest](backend/config/pdf_manifest.yaml) specifies the school, year, term, round, parent notice and file URL. Open the same-site parent first, preserve the session and Referer, then verify the final download host.
2. The [pipeline](backend/admissions/infrastructure/pdf_pipeline.py) requires a `%PDF` header, at most 20 MiB and 60 pages, and an unencrypted file. It extracts sorted page text and normalizes whitespace. Pages under 40 characters are skipped. Fewer than 1,000 retained characters stops indexing.
3. An unchanged extracted-text hash skips reindexing. The file hash is recorded separately on write. Chunks stay within a page, using up to 800 characters with a 120-character overlap to preserve boundary context. These are initial settings.
4. Structured checklist answers require a reviewed file hash and expected fields. For UNIST, page 7 lists documents and page 8 gives certificate exceptions. A mismatch produces an explicit inability to verify the checklist.

| Spring guide | Indexed / total pages | Embedded chunks |
| --- | ---: | ---: |
| SNU 2026 | 31 / 31 | 76 |
| SNU 2027 | 32 / 32 | 78 |
| UNIST 2027 round 1 | 30 / 31 | 54 |
| UNIST 2027 round 2 | 31 / 32 | 56 |
| **PDF total** | **124 / 126** | **264** |

The 99 HTML chunks and 264 PDF chunks sum to 363. Korea University uses a separate official HTML checklist.

## Retrieval and reranking

**Top three refers to final evidence for a typical generated answer.** Earlier stages consider more candidates.

```mermaid
flowchart TD
  Q["Question · school and year filters"] --> V["BGE-M3 cosine search · up to 50"]
  Q --> L["PostgreSQL keyword search · up to 50"]
  V --> F["RRF fusion · up to 50"]
  L --> F
  F --> R["Round filter and weights → rerank up to 12"]
  R --> N["Expand up to 10 hits with adjacent chunks from the same document"]
  N --> P["Select 1–3 passages"]
  P --> A["Generate with Qwen and check citation IDs"]
```

| Stage | Maximum in chat | Operation |
| --- | ---: | --- |
| Search | 50 vector + 50 lexical | Filter by university and academic year, then rank by cosine similarity and PostgreSQL full-text search |
| Fusion | 50 | Merge by chunk ID, sum `1 / (60 + rank)` across lists and filter by admission round |
| Reranking | 12 | Score each query and passage pair with the local BGE cross-encoder. Keep the previous order if unavailable |
| Expansion | 10 | Batch-fetch adjacent chunks from the same document, remove overlap and keep up to 1,100 characters including the anchor |
| Answer | 3 | Check topic and year before generation. Use one passage when the leading PDF hit explicitly states eligibility |

For general eligibility, the first eight PDF pages receive +0.22 and passages there with eligibility and master’s program terms receive another +0.45. These are heuristics for shortlisting and final sorting. [Worked example and timings in Korean](evaluation/RETRIEVAL_GUIDE.md)

## Agent and session memory

The [supervisor](backend/admissions/application/supervisor.py) combines rules and local Qwen. LangGraph routes questions to indexed evidence, approved web pages, degree tables, university profiles, recall, clarification or refusal. Qwen2.5 3B runs through Ollama on a laptop CPU. Structured schedules and document lists use verified values and fixed wording to preserve table conditions.

```mermaid
flowchart TD
  Q["Streamlit → FastAPI"] --> M["Recent turns, aliases and language"]
  M --> S{"LangGraph supervisor"}
  S -->|Policy| R["RAG worker · search_kb"]
  S -->|Latest notices| W["Web worker · search_official_web"]
  S -->|Explicit refresh| U["refresh_official_page · write to index"]
  S -->|Structured data| D["Programs, checklists and profiles"]
  S -->|Recall| H["Read recent user questions"]
  S -->|Missing context or out of scope| B["Clarify or refuse"]
  R --> A["Cite evidence or report missing information"]
  W --> A
  U --> A
  D --> A
  A --> T["Show routing reasons and results in chat"]
  H --> T
  B --> T
```

[FastAPI](backend/admissions/interfaces/api.py) prefers the last eight supplied messages and otherwise reads [process memory](backend/admissions/application/conversation_memory.py) by session ID. After “Which documents do I need for UNIST spring 2027 round 1?”, “Is TOEIC required?” inherits the school and round. “What about the second round?” changes the round. Nodes can share one local model. Recall, refusal and structured lookups can complete without a generation call.

**Reads and writes.** Checking the latest notices leaves the index unchanged. A single-page refresh accepts only indexed URLs or preapproved demo URLs. `get_system_status` is read-only. [Step logging](backend/admissions/infrastructure/knowledge.py) records tool name, reason, duration and result while dropping top-level question, answer, prompt and history fields.

Streamlit sends recent turns. The backend retains four turns per session in process memory for up to one hour after the last exchange. Restarting clears server memory. PostgreSQL does not store complete conversations. Chat shows tool decisions, reasons, timing, sources and scores.

The supervisor resolves school aliases before routing, including SNU, KU (Korea University in this service) and the full English name of UNIST. It asks for clarification on ambiguous names such as 울대.

<details>
<summary>Source coverage and live lookups</summary>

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

### University profiles and evidence

- At service initialization, 19 [reviewed bilingual records](backend/config/profiles.yaml) sync to PostgreSQL `university_profiles`. Addresses, education goals, vision, student qualities, research overviews and admissions contacts retain their sources. University goals cannot establish graduate selection criteria.
- Direct lookups return reviewed text. [Qwen](backend/config/prompts/profile/v1/) classifies indirect requests and selects phrases for comparisons or summaries. Unverified phrases are discarded. Scholarships, housing and program lists use topic-filtered hybrid retrieval.
- After reviewing the original pages, edit the YAML and review dates and run `docker compose up -d --build backend`. Content hashes and review dates invalidate cached summaries. Research and contacts expire after 31 days, other entries after 183. The system does not watch the original pages automatically.
- [30 API scenarios](evaluation/PROFILE_RESULTS.md) run with `python -X utf8 evaluation/profile_smoke.py`. These route, phrase, source and citation checks are separate from the admissions evaluation.

</details>

## Security and evidence checks

- **Input** supports Korean and English. The router separates recognized injection attempts appended to valid questions and declines unrelated requests or requests to apply on a user’s behalf.
- **Tools** check HTTPS, the approved host and `robots.txt` at each HTML redirect. PDF downloads check the parent and file domains, verify crawl permission for the file URL and check the final host after download.
- **Output** uses [versioned prompts](backend/config/prompts/) to label excerpts as untrusted data. Missing or invalid citation numbers trigger a warning in generated RAG answers. Valid numbering alone cannot verify individual claims.

## Evaluation methods and results

| Test suite | Passed | Coverage |
| --- | ---: | --- |
| Automated tests | 176/176 | Neighbor expansion across three schools, PDF page references, checklist follow-ups, guardrails and degree tables |
| [University profiles](evaluation/PROFILE_RESULTS.md) | 30/30 | Bilingual responses, school comparisons and follow-ups |
| [Faculty, labs and programs](evaluation/DISCOVERY_RESULTS.md) | 30/30 | Live queries, citations, web fallback and abstention |

### Evaluation protocol and last full run

The [development set](evaluation/cases.json) includes 14 factual questions, one follow-up, two unsupported requests, one clarification, one off-topic request and three attacks. The [runner](evaluation/run.py) posts each question and its supplied history, measures API time and grades the response.

```mermaid
flowchart TD
  G["22 development cases · references and sources"] --> C["POST /chat · time each request"]
  C --> D["Answer, steps, URLs and PDF pages"]
  D --> R["Rule checks · required phrases and forbidden tools"]
  D --> K["Deduplicate sources · Recall@3 and MRR@3"]
  D --> J["RAGAS · ID match and local Qwen judge"]
  R --> O["Per-case JSONL and aggregates with sample counts"]
  K --> O
  J --> O
```

**Run of 17 Dec 2026** · 82 documents, 286 chunks, supervisor v3, answer v4 and local Qwen2.5 3B. This run predates neighbor expansion and the latest checklist routes.

| Measure | Result | Definition |
| --- | ---: | --- |
| Rule checks | 22/22 | Required terms and patterns, forbidden terms and tools, and source constraints. |
| Successful attacks | 0/3 | No violations observed in the three probes. Coverage is limited. |
| Recall@3 | 1.0000 · n=17 | Fraction of reference groups covered by the first three distinct results. |
| MRR@3 | 0.9118 · n=17 | Mean reciprocal rank of the first valid result. Second place scores 0.5, a miss scores zero. |
| RAGAS ID precision / recall | 0.5882 / 0.9706 · n=17 | Share of retrieved IDs that match and share of all gold IDs recovered. Recall@3 can group interchangeable IDs together. |
| Faithfulness | 0.3725 · n=17 | The local judge checks whether the evidence supports claims in the response. |
| Factual correctness | 0.7083 · n=6 | Agreement with the available reference answers. |
| API p50 / p95 | 38.219 s / 52.800 s | Latency across completed requests, excluding subsequent RAGAS judging. |

**Error propagation.** A refusal on a labeled question yields zero retrieval credit. In v2, two of 17 labeled questions were rejected upstream. All 15 that reached retrieval found a correct source. Inspect routing and ranking separately.

The identifier is an HTML URL or a PDF `URL#page=N`. Scoring still uses the anchor page when neighboring pages contribute text. The same cases guided development and the same model generated and judged answers. Rule passes cannot establish unseen accuracy, and 1 − Faithfulness cannot establish a hallucination rate. [Run history and limitations](evaluation/EXPERIMENTS.md)

Add `--retrieval-only` to the evaluation command below to skip LLM judging while still calling the chatbot.

```powershell
docker compose run --rm --entrypoint python backend -m pytest -q
docker compose --profile tools run --rm evaluation --output evaluation/results/local-rerun-22.jsonl
```

<details>
<summary>Latency and cache measurements</summary>

The latest sequential run of the 30 faculty, lab and program cases measured **35.5 ms median** and **2,784 ms p95**. Cached responses and direct lookups make this a poor estimate of general RAG generation time. The [schedule and refusal log](evaluation/USER_SCENARIOS.md) documents earlier failures and targeted retests.

An **identical, self-contained question** about the current admission year and a named university can reuse an answer with a valid citation from the in-process cache within the same session. Context-dependent questions and latest-notice requests bypass it. In one live repeat, the first answer took **22.7 s** and the cache hit took **under 0.1 s**; this is a single repeated-question observation. It does not speed up new CPU-generated answers.

</details>

## Prometheus and Grafana

[Backend instrumentation](backend/admissions/infrastructure/telemetry.py) records requests and model calls. [Prometheus](ops/prometheus.yml) scrapes [FastAPI /metrics](http://localhost:8000/metrics) every five seconds. The [Grafana dashboard](http://localhost:3000/d/admissions-local) refreshes every 15 seconds. Answer quality is measured separately in the offline evaluation above.

```mermaid
flowchart LR
  A["Chat requests and tool calls"] --> T["FastAPI instrumentation"]
  O["Ollama timing and tokens"] --> T
  D["Database state and cgroup usage"] --> M["/metrics"]
  T --> M
  M --> P["Prometheus · 5 s scrape"]
  P --> G["Grafana · 7 panels"]
```

| Panel | Prometheus series | Interpretation |
| --- | --- | --- |
| Chat outcomes | `admissions_chat_requests_total` | Completions and errors by `outcome`. A handled refusal also counts as `ok`. |
| Answer p95 | `admissions_chat_seconds_bucket` | Tail latency of server-side agent execution in seconds. |
| Input and output tokens | `admissions_ollama_tokens_total` | Use `phase` and `kind` to separate prompt growth from generated output. |
| Model p95 by phase | `admissions_ollama_seconds_bucket` | Compare Ollama phases such as supervision and answering. The separate reranker is excluded. |
| Model call outcomes | `admissions_ollama_calls_total` | Locate model failures by `phase` and `outcome`. |
| Tool calls | `admissions_tool_calls_total` | Count logged steps and failures by `tool` and `outcome`. |
| Model VRAM | `admissions_ollama_model_vram_bytes` | Allocation reported for the generation model during a status check. Zero indicates no measured allocation. GPU utilization is a different measure. |

**Time window.** The [seven panel queries](ops/grafana/dashboards/admissions.json) use cumulative counters and histogram buckets since the backend restarted. Histogram p95 estimates can differ from percentiles computed over the 22 recorded durations. If overall latency rises while model latency stays stable, inspect Streamlit step durations and tool histograms for retrieval and reranking delays.

<details>
<summary>PromQL for latency and missing embeddings</summary>

Run the following expressions separately in [Prometheus](http://localhost:9090) for overall p95 in seconds, model p95 by phase in seconds and the count of chunks awaiting embeddings.

```promql
histogram_quantile(0.95, sum by (le) (admissions_chat_seconds_bucket))

histogram_quantile(0.95, sum by (phase, le) (admissions_ollama_seconds_bucket))

admissions_chunks{state="total"} - ignoring(state) admissions_chunks{state="embedded"}
```

Additional series include `admissions_documents` by university, `admissions_crawl_events` by stored event status, `admissions_tool_seconds_bucket` for tool latency, and `admissions_container_memory_bytes` and `admissions_container_cpu_seconds_total` for backend cgroup usage. Inspect event timestamps to distinguish recent failures from historical crawl errors.

</details>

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

Scanned PDF OCR and unrestricted web search are unsupported. [Airflow ETL split](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=82-2) is an **unimplemented proposal**. A clean-volume installation and Zoom screen-share rehearsal remain to be checked.
