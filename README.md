<a id="top"></a>
<div align="center">

# 대학원 입시 정보 에이전트

**공식 대학원 입학 자료를 근거로 답하는 로컬 LLM·RAG 에이전트**

**한국어** · [English로 보기 →](README.en.md) · [발표 자료](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) · [전체 실험](evaluation/EXPERIMENTS.md)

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

### 프로젝트 소개

서울대학교·고려대학교·UNIST의 **공식 대학원 입학 공지와 모집요강 PDF**를 검색해 답하는 로컬 RAG 에이전트입니다. Ollama에서 `qwen2.5:3b`로 답변을 생성하고 `bge-m3`로 임베딩합니다. 답변 경로에 유료 클라우드 LLM API는 사용하지 않습니다.

| 로컬 검증 스냅샷 | 결과 |
| --- | ---: |
| 공식 출처 | 대학 3곳 |
| 색인 문서 | HTML 공지 80건 + PDF 3건 = **83건** |
| 임베딩된 청크 | **287개** |
| 최근 전체 평가 · Supervisor v3 + 맥락 복원 + 코드 라우팅 규칙 | **22/22** · 공격 성공 **0/3** |
| v3 근거 문항 17개의 검색 | Recall@3 **1.000** · MRR@3 **0.912** |
| Supervisor 도입 전 v4 기준선 | 회귀 체크 **22/22** · Recall@3 **1.000** · MRR@3 **0.912** |

수집 건수는 2026-12-17 신규 UNIST 공지 1건을 추가한 로컬 DB의 실측값이며 원본 사이트가 바뀌면 다시 수집한 결과도 달라질 수 있습니다. 22문항 평가는 **추가 전 82문서·286청크 스냅샷**에서 실행했습니다. 단어·정규식·안전 규칙을 사용하므로 의미적 정확도 전체를 보증하지 않습니다. 실행별 수치와 오류 전파는 [전체 실험](evaluation/EXPERIMENTS.md)에 분리했습니다.

### 연구 질문과 방법

**연구 질문:** 제한된 공식 문서와 로컬 3B 모델만으로 대학원 입시 질문에 근거가 추적되는 답을 생성할 수 있는가? 이 저장소는 서비스 구현과 함께 검색·답변·보안의 관측 가능한 지표를 남기는 소규모 사례 연구입니다.

| 단계 | 설계 선택 | 검증 대상 |
| --- | --- | --- |
| 자료 선정 | 서울대·고려대·UNIST의 공개 공지와 승인된 모집요강 PDF만 수집. 로그인 자료와 임의 웹 검색은 제외 | 문서 URL·제목·PDF 쪽수 |
| 색인 | HTML과 PDF를 분리 처리하고 800자 청크·120자 겹침을 적용. 본문 해시로 변경분만 재임베딩 | 문서/청크/임베딩 수와 중복 여부 |
| 후보 검색 | BGE-M3 임베딩의 코사인 검색과 PostgreSQL `simple` 전문 검색을 RRF로 결합 | 정답 출처의 Recall@3·MRR@3 |
| 근거 선택 | `bge-reranker-v2-m3` 교차 인코더로 후보 순위를 다시 정함 | 답변에 전달된 상위 출처와 발췌문 |
| 답변 생성 | 같은 로컬 Qwen2.5 3B가 `supervisor/v3` 역할 프롬프트로 담당 경로를 고르고, 답변은 `v4` 근거·인용 계약을 적용 | 도구 분기, 사실 체크, 인용, 언어, 공격 시도 |

**평가 프로토콜:** 22문항은 사실 14, 후속 1, 미지원 2, 되묻기 1, 무관 1, 주입·외부 URL 유도 3문항입니다. 정답 출처가 표시된 17문항에서 최종 근거의 Recall@3·MRR@3를 계산합니다. 현재 v3 프롬프트+맥락 복원+코드 라우팅 규칙의 전체 실행은 **22/22**이며 정답 출처 검색은 **17/17**입니다. 동일 문항을 개발 중 반복 사용했으므로 독립 테스트 성능으로 해석하지 않습니다. 수정 전 안전한 과잉 거절 1건과 수정 후 재평가를 [전체 실험·오류 전파](evaluation/EXPERIMENTS.md)에 구분했습니다. [지표 정의](evaluation/README.md)

### 핵심 구현

| 영역 | 구현 |
| --- | --- |
| **수집** | 승인 사이트의 HTML과 모집요강 PDF를 별도 파이프라인으로 처리하고 변경된 문서의 청크만 다시 임베딩합니다. |
| **검색** | pgvector 코사인 검색과 PostgreSQL `simple` 전문 검색을 RRF로 결합한 뒤 로컬 BGE 교차 인코더로 재정렬합니다. |
| **에이전트** | 같은 Qwen 모델의 `supervisor/v3` 프롬프트가 LangGraph에서 RAG·공식 웹·되묻기·거절을 선택합니다. 식당·맛집 등 범위 밖 요청은 모델 호출 전에 거절하고, `reject`를 검색으로 바꾸지 않습니다. 명백한 입시 질문의 잘못된 되묻기와 URL 갱신 권한은 코드에서 검증합니다. |
| **대화 맥락** | API가 세션별 최근 4턴을 1시간 동안 프로세스 메모리에 보관합니다. RAG는 후속 질문의 학교·학년도·주제를 복원해 검색하고, 복원된 질문을 단계 기록에 표시합니다. 재시작하면 서버 메모리는 초기화됩니다. |
| **답변** | 버전 관리하는 답변 `v4` 프롬프트로 공식 근거와 유효한 인용 번호를 제한합니다. 질문 언어에 따라 한국어 또는 영어로 답하도록 지시합니다. |
| **관측** | Streamlit에서 도구 선택·발췌문·점수·인용·토큰을 보여 주고 Prometheus·Grafana에서 집계 지표를 확인합니다. |
| **반복 질문** | 올해 학년도·지원 대학이 명시된 동일 질문은 1시간 인메모리 캐시를 사용합니다. 문서 수·최종 갱신 시각이 달라지면 폐기하며, 최신 공지·갱신·후속 질문은 캐시하지 않습니다. |

```mermaid
flowchart LR
  SRC[공식 공지와 PDF] --> ING[HTML / PDF 수집]
  ING --> DB[(PostgreSQL + pgvector)]
  USER[Streamlit] --> API[FastAPI] --> SUP[LangGraph Supervisor]
  API <--> MEM[세션 맥락 · 인메모리]
  SUP --> RAG[지식 검색 에이전트] --> DB
  SUP --> WEB[공식 웹 에이전트] --> SRC
  RAG --> RR[로컬 BGE 재랭커]
  SUP --> QWEN[Ollama / Qwen2.5 3B]
  MET[Prometheus] -->|/metrics 수집| API
  MET --> GRAF[Grafana]
```

실시간 공식 공지 조회는 **읽기 전용**입니다. DB를 갱신하려면 승인된 URL에 대한 명시적 새로고침 요청이 필요합니다. 월간 스케줄러는 별도의 유지 관리 경로입니다.

채팅 화면은 질문을 먼저 표시하고 FastAPI `/chat/stream`의 실제 단계 이벤트로 Supervisor 분류, RAG/공식 웹 조회, Qwen 답변 생성과 경과 시간을 갱신합니다. 완료 후에는 호출 흐름과 상세 도구 기록을 남깁니다. 브라우저가 최근 4턴을 전달하며, API도 같은 세션의 최근 대화를 보관합니다. “그럼 UNIST는?” 같은 후속 질문은 이전 학교·학년도·주제를 복원해 검색하고 `context_resolve` 단계에 검색 질문을 표시합니다. 첫 화면에는 공식 자료로 검증한 2027학년도 예시 질문 3개를 두었습니다. 답변 본문은 생성이 끝난 뒤 표시하며 토큰 단위 스트리밍은 하지 않습니다. Supervisor는 일반 코딩·임의 웹 검색·대리 지원·합격 가능성 예측 등 서비스 밖 요청을 수행하지 않습니다.

**언어 정책:** 한국어와 영어 질문만 받습니다. 학교명·URL·악성 지시 꼬리를 제외하고 한글/영문 문자 비율이 높은 쪽으로 답변 언어를 정하며, 같으면 한국어를 선택합니다. 다른 문자 체계와 감지 가능한 제3언어는 Supervisor 전에 거절하고, `supervisor/v3` 프롬프트에도 같은 범위를 명시했습니다. 짧고 모호한 라틴 문자 질문은 언어 감지의 한계가 있어 추가 검증이 필요합니다.

### 발표 자료와 시연

[Figma Slides](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42)는 앞의 **Brief 5장**과 뒤의 **기술 상세·증거 19장 및 제안 1장**으로 구성했습니다. Brief 하단 링크에서 관련 상세 장표로 이동할 수 있습니다. [연구형 상세 기록](PRESENTATION_PLAN.md)은 설계 이유·지표 정의·골든셋 한계·오류 전파와 실제 Streamlit·DB·Grafana 캡처 출처를 정리합니다. 마지막 [Airflow ETL 분리 장표](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=82-2)는 **미구현 변경안**이며 현재 수집·스케줄러 구조를 바꾸지 않았습니다. [시연 순서도](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=35-98)는 사전 확인 → 갱신 → 색인 → 질문 → 관측의 다섯 단계입니다. 실제 시연을 녹화했고 장표 12·21·22·24에 해당 화면을 반영했습니다.

[![신규 공지 수집·색인·답변 시연 화면](presentation/evidence/demo-refresh.png)](https://drive.google.com/file/d/13uxiSBIuc_wRMbQrz5bY5nUO1HXNKvJr/view?usp=drivesdk)

[Google Drive에서 시연 영상 보기](https://drive.google.com/file/d/13uxiSBIuc_wRMbQrz5bY5nUO1HXNKvJr/view?usp=drivesdk) · [저장소 영상 파일 (WebM, 9.6 MB)](presentation/evidence/demo-unist-refresh.webm) · [수집 전후 상태 JSON](presentation/evidence/demo-state.json) · [답변 인용 화면](presentation/evidence/demo-citation.png)

### 로컬 실행

Docker Desktop과 PowerShell이 필요합니다. 저장소 루트에서 순서대로 실행합니다. 첫 실행에는 모델 다운로드와 초기 색인이 포함됩니다.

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

SQL 명령은 기존 볼륨에 하이브리드 검색 스키마를 재적용하기 위한 것입니다. 새 DB에는 초기화 시 자동 적용됩니다. 기존 볼륨에 모델·문서가 있으면 다운로드와 초기 수집은 생략할 수 있습니다. 재랭커도 첫 기동에 별도 모델을 다운로드합니다. `docker compose down -v`는 DB·모델 볼륨을 삭제합니다.

`warm-faq.ps1`은 공식 근거가 확인된 2027학년도 예시 질문 3개를 미리 질의하고, 두 번째 요청이 실제 캐시에서 반환되는지 검사합니다. 백엔드를 재시작하면 인메모리 캐시가 비워지므로 시연 직전에 다시 실행하세요.

| 화면 | 주소 |
| --- | --- |
| 채팅·수집·DB·프롬프트 평가 | http://localhost:8501 |
| FastAPI 문서 | http://localhost:8000/docs |
| Grafana | http://localhost:3000 |
| Prometheus | http://localhost:9090 |

Grafana 계정은 `admin`, 비밀번호는 `.env`의 `GRAFANA_ADMIN_PASSWORD`입니다. `.env.example`의 값은 로컬 개발용이며 Streamlit에는 로그인 기능이 없습니다.

### 증분 수집·평가 확인

아래 UNIST 공지는 2026-12-17 시연에서 **실제로 신규 삽입**했습니다. 해당 URL의 문서 수는 `0 → 1`, 전체 문서는 `82 → 83`, 임베딩 청크는 `286/286 → 287/287`이었습니다. 현재 로컬 DB에서는 URL 수가 `1`이어야 합니다.

```powershell
$demoUrl = 'https://adm-g.unist.ac.kr/admg/community/notice.do?mode=view&articleNo=308605'
docker compose exec -T db psql -U admissions -d admissions -tAc "SELECT count(*) FROM documents WHERE url='$demoUrl';"
```

Streamlit의 승인된 한 페이지 갱신에서 `action: inserted`, `embedded_chunks: 1`을 확인했습니다. 이어서 DB에서 해당 문서의 청크 1개와 임베딩 1개를 확인했고, “수강신청을 안 하거나 등록금을 안 내면 등록후포기가 자동 처리되나요?”라는 질문에 새 공지가 `[1]`로 인용됐습니다. 다음 명령으로 저장 상태와 검색 결과를 다시 확인할 수 있습니다.

```powershell
docker compose exec -T db psql -U admissions -d admissions -c "SELECT d.title, count(c.id) AS chunks, count(c.embedding) AS embedded FROM documents d LEFT JOIN chunks c ON c.document_id=d.id WHERE d.url='$demoUrl' GROUP BY d.title;"
docker compose --profile tools run --rm crawler search 'UNIST 2027 전기 1차 수강신청 미완료 등록금 미납 등록후포기 자동' --limit 10
```

같은 URL을 다시 갱신하면 `unchanged`가 정상이며 `inserted`는 처음 한 번만 확인할 수 있습니다.

### 평가와 모니터링

```powershell
./scripts/check.ps1
docker compose run --rm --entrypoint python backend -m pytest -q
docker compose --profile tools run --rm evaluation --retrieval-only --output evaluation/results/supervisor-v3-22.jsonl
docker compose --profile tools run --rm evaluation --output evaluation/results/supervisor-v3-context-fixed-full-judge-22.jsonl
```

`--retrieval-only`도 로컬 Qwen 답변은 생성하고 RAGAS의 LLM 판정만 생략합니다. 현재 v3+맥락 복원 22문항 전체 실행은 **22/22**, Recall@3 **1.0000**, MRR@3 **0.9118**, 공격 성공 **0/3**, CPU API p50 **38.2초**입니다. 로컬 Qwen RAGAS 판정은 Faithfulness **0.3725(17건)**, FactualCorrectness **0.7083(6건)**이며 3B 판정자는 미보정 상태입니다. Faithfulness의 여집합을 실측 환각률로 보지 않습니다. 수정 전 **21/22**와 이전 v2 **19/22**는 [전체 실험](evaluation/EXPERIMENTS.md)에 구분했습니다.

요청별 도구 선택·검색 근거는 Streamlit 내부 동작에서, 토큰·지연·크롤링 결과·컨테이너 CPU와 메모리는 Grafana에서 확인합니다. 이 프로젝트를 검증한 PC에서는 Qwen이 CPU로 실행됐고 GPU 사용률은 추정해 표시하지 않습니다.

### 코드 위치와 한계

| 경로 | 역할 |
| --- | --- |
| [`backend/`](backend/) | FastAPI와 domain·application·infrastructure·interfaces 4계층, 에이전트·수집·PDF 색인·계측 |
| [`frontend/`](frontend/) | FastAPI만 호출하는 Streamlit UI |
| [`reranker/`](reranker/) | 로컬 BGE 교차 인코더 서비스 |
| [`evaluation/`](evaluation/) | 22문항 회귀셋·로컬 RAGAS·결과 문서 |
| [`ops/`](ops/) | Prometheus·Grafana 설정 |
| [`scripts/`](scripts/) · [`tests/`](tests/) | 환경 점검과 테스트 |

크롤러는 `robots.txt`, 허용 도메인·경로와 리다이렉트, 요청 간격, 재시도, 본문 해시를 검사하고 로그인 자료는 제외합니다. PDF 쪽수는 보존하지만 스캔 PDF OCR은 지원하지 않습니다. 검색 관련성 임계값은 아직 보정되지 않았고, 깨끗한 볼륨의 전체 설치와 Zoom 화면 공유 리허설은 추가 확인이 필요합니다.

---

<div align="center">

[↑ 맨 위로](#top) · [English](README.en.md) · [발표 자료](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) · [전체 실험](evaluation/EXPERIMENTS.md)

<sub>로컬 대학원 입시 RAG · 공식 출처 · 재현 가능한 평가</sub>

</div>
