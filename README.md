<a id="top"></a>
<div align="center">

# Graduate Admissions Agent
### 대학원 입시 정보 에이전트

**Official-source graduate admissions Q&A with a local LLM and observable RAG**<br/>
**공식 대학원 입학 자료를 근거로 답하는 로컬 LLM·RAG 에이전트**

[English](#english) · [한국어](#korean) · [Presentation / 발표 자료](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) · [Evaluation / 평가](evaluation/RESULTS.md)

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

<a id="english"></a>
## English

### Project at a glance

This agent answers questions about graduate admissions at **Seoul National University, Korea University, and UNIST** using their official notices and admissions PDFs. Ollama runs `qwen2.5:3b` for answers and `bge-m3` for embeddings on the local machine. No paid cloud LLM is used in the answer path.

| Verified local snapshot | Result |
| --- | ---: |
| Official sources | 3 university websites |
| Indexed documents | 79 HTML notices + 3 PDFs = **82** |
| Embedded chunks | **286** |
| Final regression checks | **22/22** |
| Retrieval on 17 sourced questions | Recall@3 **1.000** · MRR@3 **0.912** |

The counts describe one local database snapshot; a fresh crawl may differ as the source websites change. The regression checks use keywords, regular expressions, and safety rules, so they do not establish full semantic correctness. [Methods and results](evaluation/RESULTS.md).

### What I built

| Area | Implementation |
| --- | --- |
| **Collection** | Polite, allowlisted HTML crawling plus a separate PDF pipeline; changed documents are upserted and only changed chunks are embedded. |
| **Retrieval** | pgvector cosine search + PostgreSQL `simple` full-text search → reciprocal rank fusion → local BGE cross-encoder reranking. |
| **Agent** | A LangGraph supervisor routes to a knowledge-base agent or an official-web agent. Four selectable tools cover stored search, live official notices, explicit page refresh, and read-only system status. |
| **Answer** | Versioned `v4` prompts constrain Qwen to numbered official excerpts and valid citations. The question controls Korean/English response language. |
| **Observability** | Streamlit exposes tool choices, retrieved excerpts, scores, citations, and token counts. Prometheus and Grafana show aggregate token, latency, crawl, and container metrics. |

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
```

The SQL command reapplies the hybrid-search schema to existing volumes; a new database runs it during initialization. Existing model and data volumes let you skip the pulls and initial ingestion. The first reranker startup downloads its separate model. Keep the database and model volumes when stopping the stack; `docker compose down -v` removes them.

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
docker compose --profile tools run --rm evaluation --retrieval-only --output evaluation/results/hybrid-v4-final-22.jsonl
docker compose --profile tools run --rm evaluation --output evaluation/results/hybrid-v4-final-judge-22.jsonl
```

`--retrieval-only` still generates every answer with local Qwen; it skips only the LLM-based RAGAS judge. The final run passed **22/22** regression checks and **0/3** attack probes. CPU response latency was **33.0 s p50 / 58.9 s p95**. Search, prompts, and answer handling changed together between the baseline and final run, so the improvement cannot be attributed to reranking alone. The local 3B judge's mean Faithfulness (**0.3775**, n=17) is unstable and must not be read as a measured hallucination rate. See [evaluation design](evaluation/README.md) and [full results](evaluation/RESULTS.md).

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

<a id="korean"></a>
## 한국어

### 프로젝트 소개

서울대학교·고려대학교·UNIST의 **공식 대학원 입학 공지와 모집요강 PDF**를 검색해 답하는 로컬 RAG 에이전트입니다. Ollama에서 `qwen2.5:3b`로 답변을 생성하고 `bge-m3`로 임베딩합니다. 답변 경로에 유료 클라우드 LLM API는 사용하지 않습니다.

| 로컬 검증 스냅샷 | 결과 |
| --- | ---: |
| 공식 출처 | 대학 3곳 |
| 색인 문서 | HTML 공지 79건 + PDF 3건 = **82건** |
| 임베딩된 청크 | **286개** |
| 최종 회귀 체크 | **22/22** |
| 근거 문항 17개의 검색 | Recall@3 **1.000** · MRR@3 **0.912** |

수집 건수는 한 로컬 DB의 실측값이며 원본 사이트가 바뀌면 다시 수집한 결과도 달라질 수 있습니다. 22문항 체크는 단어·정규식·안전 규칙을 사용하므로 의미적 정확도 전체를 보증하지 않습니다. [평가 결과](evaluation/RESULTS.md)에 해석 범위를 적었습니다.

### 핵심 구현

| 영역 | 구현 |
| --- | --- |
| **수집** | 승인 사이트의 HTML과 모집요강 PDF를 별도 파이프라인으로 처리하고 변경된 문서의 청크만 다시 임베딩합니다. |
| **검색** | pgvector 코사인 검색과 PostgreSQL `simple` 전문 검색을 RRF로 결합한 뒤 로컬 BGE 교차 인코더로 재정렬합니다. |
| **에이전트** | LangGraph Supervisor 아래 저장 지식 검색과 공식 웹 조회 에이전트를 두고, 검색·실시간 조회·명시적 갱신·상태 확인 도구를 선택합니다. |
| **답변** | 버전 관리하는 `v4` 프롬프트로 공식 근거와 유효한 인용 번호를 제한합니다. 질문 언어에 따라 한국어 또는 영어로 답하도록 지시합니다. |
| **관측** | Streamlit에서 도구 선택·발췌문·점수·인용·토큰을 보여 주고 Prometheus·Grafana에서 집계 지표를 확인합니다. |

실시간 공식 공지 조회는 **읽기 전용**입니다. DB를 갱신하려면 승인된 URL에 대한 명시적 새로고침 요청이 필요합니다. 월간 스케줄러는 별도의 유지 관리 경로입니다. 위 구조도에서 전체 흐름을 볼 수 있습니다.

### 발표 자료와 시연

[Figma Slides](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42)는 앞의 **Brief 5장**과 뒤의 **기술 상세 15장**으로 구성했습니다. Brief 하단 링크에서 관련 상세 장표로 이동할 수 있습니다. [시연 순서도](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=35-98)는 사전 확인 → 갱신 → 색인 → 질문 → 관측의 다섯 단계입니다. Figma 발표 모드에서 GIF가 정지 화면으로 표시되므로 신규 공지 삽입은 실행 중인 앱에서 직접 보여 줘야 합니다.

### 로컬 실행

Docker Desktop과 PowerShell이 필요합니다. 저장소 루트에서 위 **Run locally** 명령을 순서대로 실행합니다. 처음에는 모델 다운로드와 초기 색인이 필요합니다. 기존 볼륨에 모델·문서가 있으면 다운로드와 초기 수집은 생략할 수 있습니다. `docker compose down -v`는 DB·모델 볼륨을 삭제합니다. 접속 주소는 위 **Local UI** 표에 있습니다.

### 증분 수집·평가 확인

위 **Verify an incremental update**의 UNIST URL은 초기 배치에서 제외한 시연용 공지입니다. 먼저 DB 건수가 `0`인지 확인한 뒤 Streamlit에서 해당 URL의 새로고침을 요청합니다. 내부 단계의 `inserted`, `embedded_chunks > 0`을 확인하고 SQL의 `chunks = embedded`와 검색 결과의 URL을 대조합니다. 같은 URL을 다시 실행하면 `unchanged`가 정상입니다.

위 **Evaluate and inspect** 명령은 환경 점검, 테스트, 22문항 평가를 실행합니다. `--retrieval-only`도 로컬 Qwen 답변은 생성하고 RAGAS의 LLM 판정만 생략합니다. 최종 회귀 체크는 **22/22**, 공격 성공은 **0/3**, CPU 응답 지연은 **p50 33.0초 / p95 58.9초**였습니다. 기준선과 최종판 사이에 검색·프롬프트·답변 처리가 함께 바뀌었으므로 향상을 재랭커 하나의 효과로 해석하지 않습니다. 로컬 3B 판정자의 Faithfulness 평균 **0.3775(n=17)**도 실제 환각률이 아닙니다. [평가 설계](evaluation/README.md)와 [전체 결과](evaluation/RESULTS.md)를 참고하세요.

### 코드 위치와 한계

`backend/`는 FastAPI와 4계층(domain·application·infrastructure·interfaces), `frontend/`는 API만 호출하는 Streamlit, `reranker/`는 로컬 교차 인코더, `evaluation/`은 회귀셋과 RAGAS, `ops/`는 모니터링 설정입니다. 위 **Repository map**에서 각 폴더로 이동할 수 있습니다.

크롤러는 `robots.txt`, 허용 도메인·경로와 리다이렉트, 요청 간격, 재시도, 본문 해시를 검사하고 로그인 자료는 제외합니다. PDF 쪽수는 보존하지만 스캔 PDF OCR은 지원하지 않습니다. 검색 관련성 임계값은 아직 보정되지 않았고, 깨끗한 볼륨의 전체 설치와 Zoom 화면 공유 리허설은 추가 확인이 필요합니다.

---

<div align="center">

[↑ Back to top / 맨 위로](#top) · [Slides / 발표 자료](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) · [Evaluation / 평가](evaluation/RESULTS.md)

<sub>Local-first admissions RAG · Official sources · Reproducible evaluation</sub>

</div>
