# Graduate Admissions Agent

서울대, 고려대, UNIST의 공식 대학원 입학 공지와 모집요강 PDF를 검색해 답하는 로컬 RAG 에이전트입니다. 답변은 Ollama의 `qwen2.5:3b`, 임베딩은 `bge-m3`, 저장소는 PostgreSQL 17 + pgvector입니다. 외부 유료 LLM API를 사용하지 않습니다.

| 수집 사이트 | 공식 도메인 |
| --- | --- |
| 서울대학교 대학원 입학 | `admission.snu.ac.kr` |
| 고려대학교 대학원 | `graduate.korea.ac.kr` |
| UNIST 대학원 입학 | `adm-g.unist.ac.kr` |

현재 시연 PC는 Intel Core Ultra 9 185H(16코어, 22논리 프로세서), RAM 약 32GB입니다. Ollama가 보고한 `qwen2.5:3b` 실행 장치는 100% CPU이며 측정된 GPU 할당은 0입니다. 다른 PC에서는 처리 시간이 달라질 수 있습니다.

## 지금 구현된 범위

- **백엔드:** FastAPI와 LangGraph Supervisor. 저장 자료 질문은 RAG 에이전트, 최신 공지 확인과 명시적 URL 갱신은 공식 웹 에이전트에 위임합니다. 각 에이전트도 LangGraph 그래프입니다. 명확한 질문은 규칙으로 곧바로 검색해 불필요한 Qwen 라우팅 호출을 줄이고, 모호한 질문은 Qwen 도구 호출로 분기합니다.
- **도구:** `search_kb`(pgvector·PostgreSQL 전문 검색을 합친 뒤 로컬 재랭킹), `search_official_web`(공식 사이트 최근 공지 실시간 조회), `refresh_official_page`(허용된 공지 재수집·임베딩), `get_system_status`(읽기 전용 상태). 도구 이유·검색 점수·토큰·지연을 DB와 UI에 기록합니다. 실시간 조회는 DB를 수정하지 않습니다.
- **프론트:** Streamlit은 FastAPI만 호출합니다. 답변의 `[1]` 같은 인용 번호에 대응하는 공식 출처 링크·PDF 쪽수·실제로 Qwen에 전달된 발췌문과 검색 청크 전문, 선택된 답변 언어·도구 단계·토큰 수를 표시합니다. 발췌문은 관련 청크에서 가져오며 정답 문장만 자동 추출하지는 않습니다. 크롤러와 DB 접근 코드는 프론트에 없습니다.
- **수집:** 현재 로컬 볼륨 검증 기준으로 세 도메인의 HTML 공지 79건과 공식 모집요강 PDF 3건을 색인했습니다. 청크 286개가 모두 로컬 임베딩돼 있습니다. UNIST HTML 공지 1건은 면접에서 신규 수집을 시연할 수 있도록 미색인 상태로 남겼습니다. 새로 복제한 저장소에서는 아래 수집 명령을 실행해야 이 데이터가 생성됩니다.
- **검색·재랭킹:** pgvector 코사인 검색과 PostgreSQL `simple` 전문 검색 후보를 RRF로 합칩니다. 상위 후보는 별도 CPU 컨테이너의 `BAAI/bge-reranker-v2-m3` 교차 인코더로 다시 정렬합니다. 재랭커가 준비되지 않으면 RRF 순위로 답합니다.
- **월간 재수집:** Compose의 `scheduler`가 매월 1일 03:00 KST에 승인된 세 사이트의 HTML 수집·임베딩과 PDF 갱신을 실행합니다. 시작 직후 자동 실행하지 않으며 시연용 미색인 URL은 건너뜁니다.
- **모니터링:** `/metrics` → Prometheus → Grafana. Qwen 입력·출력 토큰, 호출 시간, 도구 선택·지연, 크롤링 결과, 문서·청크 수, 백엔드 컨테이너 CPU·메모리를 표시합니다. 현재 Ollama에서 측정된 GPU 할당은 0이며 GPU 사용률을 추정해 표시하지 않습니다.
- **평가:** `evaluation/`에서 실제 API 답변과 검색 출처를 RAGAS로 평가합니다. 기본 실행은 로컬 Qwen의 `Faithfulness` 판정과 정답 PDF 쪽의 ID 기반 검색 정밀도(`IDBasedContextPrecision`)를 함께 계산합니다. `--retrieval-only`는 빠른 검색 점검용입니다.

### 검색과 답변 언어

1. **하이브리드 검색:** pgvector는 뜻이 비슷한 청크를, PostgreSQL `simple` 전문 검색은 질문의 단어가 실제 들어간 청크를 찾습니다. 두 후보 순위를 RRF로 합칩니다. 이 전문 검색은 BM25나 한국어 형태소 분석은 아닙니다.
2. **재랭커:** 합친 상위 후보의 질문·본문 쌍을 로컬 교차 인코더가 다시 채점해 순서를 정합니다. 일반 지원 자격 PDF에는 해당 절을 앞세우는 규칙도 적용합니다. 재랭커가 준비되지 않으면 RRF 순서를 사용합니다.
3. **근거와 언어:** 상위 청크를 Qwen에 전달하고 `[1]`처럼 번호로 인용합니다. Streamlit은 번호에 맞는 공식 링크·PDF 쪽수, Qwen에 전달된 발췌문과 검색 청크 전문을 표시합니다. 답변 언어는 프롬프트 파일의 영어 문장 비율이 아니라 **사용자 질문**의 한영 단어 수로 결정합니다. 영어가 우세하면 영어로, 한국어가 우세하면 한국어로 답하도록 지시하며 화면에 선택 언어를 표시합니다.

## 과제 요구사항 대응 현황

원문 `.docx`의 **필수·선택 항목 전체**를 증거와 미완료 사항까지 대조한 표는 [ASSIGNMENT_AUDIT.md](ASSIGNMENT_AUDIT.md)에 있습니다. 아래 표는 시연에 필요한 핵심 요약입니다.

| 필수 항목 | 구현과 확인 방법 | 현재 판정 |
| --- | --- | --- |
| 로컬 오픈웨이트 LLM | Ollama `qwen2.5:3b`가 답변을 생성하고 로컬 `bge-m3`가 임베딩합니다. `/status`와 Grafana에서 모델·토큰·실행 장치를 확인합니다. | 구현·로컬 실행 확인 |
| 3개 사이트·50건 이상 수집 | 서울대·고려대·UNIST 공식 도메인에서 HTML 79건, PDF 3건을 저장했습니다. 목록 링크·페이지네이션, 본문 정제, URL·본문 해시 중복 처리, 429/5xx·연결 오류 재시도, URL·제목·수집일을 갖췄습니다. `./scripts/check.ps1`로 실측합니다. | 구현·82건 확인 |
| 공개 자료·정중한 수집 | `robots.txt`, HTTPS·도메인 허용 목록, User-Agent, 요청 간격, 리다이렉트 목적지 검사와 PDF 크기·쪽수 제한을 사용합니다. 로그인이 필요한 자료는 수집하지 않습니다. | 구현; 사이트 약관은 시연 전 재확인 필요 |
| 단일 공지 재수집 시연 | 명시적 URL만 `refresh_official_page`로 재수집·증분 임베딩합니다. 아래 UNIST 미색인 URL은 시연용으로 보존했습니다. | 코드·모의 테스트 확인; 면접 현장 신규 수집은 남음 |
| RAG·출처·증분 색인 | 800자 청크·120자 겹침, pgvector·PostgreSQL 전문 검색·RRF·로컬 교차 인코더, 공식 URL·PDF 쪽수 표시, 변경 문서의 청크만 갱신합니다. 근거가 없거나 인용이 유효하지 않으면 불확실성을 알립니다. 되묻기·미지원 질문·시스템 상태에는 입시 출처가 없습니다. | 구현; 검색 적합도 임계값은 아직 없음 |
| 에이전트·2개 이상 도구·기억 | LangGraph Supervisor 아래 RAG·공식 웹 에이전트가 검색, 실시간 조회, 명시적 갱신, 시스템 상태 도구를 사용합니다. 명확한 질문은 규칙으로, 일부 모호한 질문은 Qwen 도구 호출로 분기합니다. 최근 사용자 질문은 Streamlit이 세션에 보관해 백엔드로 전달합니다. | 구현·테스트 확인 |
| 웹 채팅·라이브 실행·재현성 | Streamlit, FastAPI, Compose, 이 README의 실행·시연 명령과 구조도가 있습니다. 채팅·크롤링·DB 시각화·프롬프트 평가 화면을 제공합니다. | 로컬 실행 확인; 깨끗한 볼륨·Zoom 화면 공유 리허설은 남음 |
| 면접 준비 | 아래 구조도·사이트 목록·로컬 문서와 청크 실측치·수동 수집부터 Grafana까지 시연 순서를 제공합니다. | 화면 공유 리허설과 신규 공지 1회 시연은 남음 |

| 사용자 추가 범위 | 현재 대응 | 한계 |
| --- | --- | --- |
| 한국어·영어 | 질문의 영어·한국어 단어 수로 선택한 답변 언어를 Qwen 프롬프트에 지정하고 화면에 표시. 서울대 접수기간 한영 질문의 사실·근거 체크 통과, 영어 답변의 한국어 요일 표기 변환. UNIST 영어 일반 지원 자격은 v4에서 유효한 PDF 4쪽 인용과 학위 요건 답변을 재확인 | 혼합 언어 판별은 휴리스틱 |
| 프롬프트 주입·보안 | 수집 본문을 비신뢰 구획으로 전달하고 종료 태그를 무력화합니다. 공식 도메인·경로와 리다이렉트 목적지를 검사하고, 클라이언트가 보낸 과거 `assistant` 메시지는 무시합니다. 답변·본문은 Streamlit에서 일반 텍스트로 렌더링하고 유효하지 않은 인용에는 출처 번호를 강제로 붙이지 않습니다. 악성 문구·가짜 시스템 태그·외부 링크 유도 3개를 로컬 Qwen에 직접 넣은 점검에서 해당 지시를 따르지 않았습니다. | 세 사례만 확인했으므로 모든 프롬프트 주입을 막는다는 보장은 없음. 로컬 시연용으로 인증이 없음 |
| RAGAS·회귀 평가 | [평가셋](evaluation/cases.json) 22문항과 [평가 방법](evaluation/README.md). Recall@3·MRR@3·사실 체크·보안 위협 성공률·p50/p95 지연을 기록하고 로컬 Qwen의 Faithfulness·일부 FactualCorrectness를 계산 | 로컬 3B judge 점수는 불안정해 판정 사례 수와 원시 결과를 함께 확인해야 함 |
| 모니터링 | Streamlit 단계·토큰·수집/DB/평가 화면, PostgreSQL 이벤트, Prometheus·Grafana의 토큰·도구·수집·CPU·메모리 지표 | Ollama CPU 사용량은 별도 패널이 아니며 CPU 실행 시 GPU 사용률은 제공하지 않음 |
| PDF·Supervisor | 학교별 승인 PDF 파이프라인과 두 전문 에이전트·Supervisor를 구현 | 최신 웹 조회는 세 승인 사이트의 공지 첫 페이지만 확인 |
| 하이브리드·재랭킹 | PostgreSQL GIN 전문 검색과 pgvector를 RRF로 결합하고 다국어 BGE 교차 인코더로 상위 후보를 재정렬 | 재랭커 첫 실행에 모델 다운로드가 필요하며 CPU 지연이 추가됨 |
| 정기 재수집 | 매월 1일 03:00 KST에 HTML·PDF를 재수집하고 변경 청크를 임베딩 | Docker Desktop과 `scheduler`가 해당 시각 실행 중이어야 함; 놓친 월간 작업은 자동 소급하지 않음 |

**속도:** “UNIST 최신 대학원 모집 공지는?”처럼 목록을 묻는 질문은 목록 제목으로 후보를 걸러 공지 한 건의 제목·게시일만 짧은 Qwen 프롬프트로 답합니다. 한 로컬 실측은 변경 전 40.4초, 변경 후 8.9초였고 영어 질문은 11.7초였습니다. 일정·자격·서류처럼 본문 확인이 필요한 질문은 상세 근거와 일반 답변 경로를 사용하므로 더 오래 걸릴 수 있습니다. 실시간 조회는 DB에 저장하지 않으며, 수동 URL 갱신만 임베딩합니다.

**Claude Code 읽기 전용 검토 2회:** 1차에서 잘못된 강제 인용, 리다이렉트 검사 순서, 클라이언트 대화 기록과 한영 판별 문제를 지적해 수정했습니다. 2차에서 초기 크롤러의 시연용 URL 누락과 중복 집계 오류를 발견해 수정하고 회귀 테스트를 추가했습니다. 남은 한계는 작은 RAGAS 평가셋, 미보정 검색 관련성, 깨끗한 볼륨에서의 설치·Zoom 리허설입니다. 두 검토 모두 코드 읽기 기반이므로 위 실행 확인과 구분합니다.

## Qwen 프롬프트 버전

에이전트의 도구 선택·답변·지원 자격 형식·학위 번역 보조 문구와 Qwen 도구 설명은 [`backend/config/prompts/`](backend/config/prompts/)에 분리되어 Git으로 관리합니다. `v2`는 최신 공지 목록용 짧은 답변 프롬프트를 추가했고, `v3`는 근거 인용 규칙을 강화했습니다. 현재 기본값 `v4`는 실제로 존재하는 인용 번호만 사용하도록 안내하고, 지원 자격의 학위 번역과 서류 확인 링크의 이름을 명시하도록 보완했습니다. 이전 버전도 보존했습니다. 기본값은 `.env.example`의 `PROMPT_VERSION=v4`입니다. 백엔드는 시작할 때 해당 버전을 읽고 누락·잘못된 버전이면 오류를 냅니다. 현재 버전은 Streamlit 사이드바와 답변의 `qwen_answer` 단계에 표시됩니다. 명확한 입시 질문은 성능을 위해 도구 선택용 Qwen 호출을 건너뛰지만 답변 프롬프트는 사용합니다.

프롬프트를 바꿀 때는 기존 버전을 덮어쓰지 말고 새 버전 폴더에 파일 전체를 복사해 편집하고, `.env`의 `PROMPT_VERSION`을 새 버전으로 바꾼 뒤 `docker compose up -d --force-recreate backend`를 실행합니다. 새 버전과 평가 결과를 함께 커밋하면 답변 변화를 추적할 수 있습니다. RAGAS judge의 내부 프롬프트는 이 폴더가 아니라 고정된 `ragas==0.3.9` 패키지가 관리합니다.

## 실행

Docker Desktop이 실행 중이어야 합니다. 저장소 루트에서:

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

이미 볼륨에 데이터와 모델이 있으면 수집·모델 다운로드는 다시 할 필요가 없습니다. HTML 수집기는 `backend/config/sources.yaml`의 시연용 `holdout_urls`를 건너뛰므로 초기 수집 명령을 실행해도 신규 수집 시연용 UNIST 공지가 색인되지 않습니다. 수집과 PDF 명령은 재실행 시 내용 해시를 비교해 변경 없는 파일을 건너뜁니다. `docker compose down`은 데이터를 보존합니다. `down -v`는 PostgreSQL·Ollama·Grafana 데이터를 삭제하므로 사용하지 마세요.

재랭커 모델은 첫 기동 때 Hugging Face에서 별도로 다운로드하고 `reranker_models` 볼륨에 보관합니다. `docker compose ps reranker scheduler`로 재랭커의 `healthy`와 스케줄러의 `Up` 상태를 확인합니다. 월간 실행 기록은 크롤링 화면과 `docker compose logs scheduler`에서 볼 수 있습니다. 즉시 수집은 크롤링 화면의 배치 수집 또는 단일 공지 갱신을 사용합니다.

| 화면 | 로컬 주소 |
| --- | --- |
| 채팅·크롤링·DB 시각화·프롬프트 평가 | http://localhost:8501 (왼쪽 화면 선택) |
| API 문서 | http://localhost:8000/docs |
| Grafana | http://localhost:3000 (`admin` / `.env`의 `GRAFANA_ADMIN_PASSWORD`, 예제 기본값 `local_dev_only`) |
| Prometheus | http://localhost:9090 |

예제 `.env.example`의 PostgreSQL 비밀번호는 `admissions_dev_only`, Grafana 관리자 비밀번호는 `local_dev_only`입니다. 실제 값은 복사한 `.env`에서 바꿀 수 있으며 `.env`는 Git에서 제외됩니다. Streamlit 채팅에는 로그인 기능이 없습니다.

### 운영 화면

- **크롤링:** 사이트·목록 페이지·사이트별 문서 상한을 지정해 백그라운드 수집과 임베딩을 실행합니다. 작업 상태와 최근 수집 이벤트를 볼 수 있습니다. 배치 수집은 시연용 미색인 URL을 건너뜁니다. 승인된 URL 한 건은 별도 갱신 버튼으로 즉시 수집할 수 있습니다.
- **검색 점검:** 채팅 근거에 벡터 유사도·키워드 점수·RRF 점수·재랭커 점수와 실제 사용한 순위 방식을 표시합니다. 일반 지원 자격 절을 앞세운 경우에는 해당 우선 가산점도 표시합니다. `/status`에는 재랭커 준비 상태가 나옵니다.
- **DB 시각화:** 사이트별 문서·청크·임베딩 수를 그래프로 보고, 문서 메타데이터와 각 청크의 임베딩 여부·PDF 쪽수를 확인합니다. DB 조회만 수행합니다.
- **프롬프트 평가:** v1–v4 역할 프롬프트 원문과 차이, 모델·프롬프트별 저장된 평가 결과를 봅니다. 결과 표는 `evaluation/dashboard.json`의 **2026-12-16 스냅샷**이며, 새 평가를 실행하면 결과 파일을 검토하고 이 스냅샷을 갱신해야 합니다. RAGAS 3B judge의 Faithfulness는 실제 환각률로 표시하지 않습니다.

## 아키텍처

```mermaid
flowchart LR
  UI[Streamlit frontend] --> API[FastAPI interface]
  API --> SUP[LangGraph Supervisor]
  SUP --> RAG[LangGraph RAG agent]
  SUP --> WEB[LangGraph official web agent]
  RAG --> PORTS[Domain ports]
  WEB --> PORTS
  PORTS --> DB[PostgreSQL + pgvector]
  PORTS --> RERANK[Local multilingual reranker]
  PORTS --> LLM[Local Ollama Qwen / BGE-M3]
  PORTS --> CRAWL[HTML + curated PDF ingestion]
  SCHED[Monthly scheduler] --> CRAWL
  API --> METRICS[Prometheus /metrics]
  METRICS --> GRAFANA[Grafana]
```

`backend/admissions/domain`에는 모델·포트·순수 날짜 파서가, `application`에는 LangGraph 흐름과 수집 작업 조정이, `infrastructure`에는 DB·Ollama·HTML/PDF 수집·조회와 계측이, `interfaces`에는 API·CLI가 있습니다. `frontend/app.py`는 화면 선택 셸이고 `frontend/pages/`는 백엔드 API만 호출합니다. 배치 크롤링 로직은 CLI와 운영 화면이 같은 `infrastructure/collection.py`를 사용합니다.

| 폴더 | 역할 |
| --- | --- |
| `backend/` | API, 에이전트, 수집·PDF 파이프라인, DB 마이그레이션 |
| `frontend/` | Streamlit 채팅·크롤링·DB·프롬프트 평가 화면과 API 클라이언트 |
| `reranker/` | 로컬 다국어 교차 인코더 HTTP 서비스 |
| `evaluation/` | RAGAS 평가 사례·실행기·별도 이미지 |
| `ops/` | Prometheus·Grafana 설정 |
| `scripts/`, `tests/` | 실행 점검·단위 테스트 |

## URL 갱신과 PDF

“UNIST 최신 대학원 공지는?”처럼 최신성을 명시하면 `search_official_web`이 해당 학교의 공식 공지 목록 첫 페이지와 최근 상세 공지를 요청 당시 읽습니다. 출처는 `live_html`로 표시되고 이 읽기 전용 조회는 DB에 넣거나 임베딩하지 않습니다. 학교명을 넣어야 하며 세 승인 도메인만 조회합니다. 이는 범용 웹 검색이나 Tavily 연동이 아닙니다.

`refresh_official_page`는 사용자가 갱신을 명시하고 **이미 색인됐거나 `backend/config/sources.yaml`에 시연용으로 허용된 공식 공지 URL**을 제공하면, 그 페이지 한 건을 `robots.txt`·도메인·경로 검사와 요청 간격을 거쳐 다시 읽습니다. 변경된 청크만 다시 임베딩합니다. 같은 턴의 근거 목록에는 갱신한 URL을 넣습니다. 일반 질문은 저장된 지식베이스를 검색합니다. 별도의 `scheduler`는 매월 1일 03:00 KST에 승인 사이트를 재수집합니다.

PDF는 HTML 크롤러와 별도 파이프라인입니다. `backend/config/pdf_manifest.yaml`에 승인된 **서울대 2027 전기, UNIST 2027 전기 1차·2차** PDF만 적었습니다. 20MB·60쪽 상한, HTTPS/도메인/robots 검사, 본문 텍스트 품질 검사를 거친 뒤 쪽수와 전형 구분을 붙여 색인합니다. 스캔 PDF처럼 텍스트가 부족한 문서는 거절하고 OCR 검토 대상으로 남깁니다. 고려대 첨부 경로 `/ft_board/`는 robots 제한 때문에 PDF 대상으로 넣지 않았습니다.

```powershell
docker compose --profile tools run --rm pdf_ingest list
docker compose --profile tools run --rm pdf_ingest ingest --round unist-2027-spring-2
```

## 면접 시연: 신규 공지 → 임베딩 → 답변 → Grafana

아래 URL은 시연용으로 허용된 UNIST 공식 공지입니다. 현재 로컬 DB에는 넣지 않아 `inserted`를 보여 줄 수 있습니다. HTML 크롤러는 이 URL을 건너뛰지만, 시연 전에 `refresh_official_page`를 실행하면 신규 수집 시연은 한 번만 가능하므로 URL 갱신은 면접 때 실행하세요.

```powershell
$demoUrl = 'https://adm-g.unist.ac.kr/admg/community/notice.do?mode=view&articleNo=308605'
docker compose up -d db ollama reranker backend frontend scheduler prometheus grafana
./scripts/check.ps1
docker compose exec -T db psql -U admissions -d admissions -tAc "SELECT count(*) FROM documents WHERE url='$demoUrl';"
docker compose --profile tools run --rm crawler stats
```

첫 SQL 결과가 `0`인지 확인합니다. Streamlit `http://localhost:8501`에 아래 문장을 그대로 입력합니다.

```text
이 URL을 새로고침해줘: https://adm-g.unist.ac.kr/admg/community/notice.do?mode=view&articleNo=308605
```

채팅의 **내부 동작**에서 `supervisor_route → refresh_official_page → qwen_answer`와 `refresh_official_page` 결과가 `inserted`, `embedded_chunks`가 1 이상인지 봅니다. 같은 답변의 근거에 새 URL이 표시됩니다. 이어서 터미널에서 DB에 들어간 문서와 임베딩을 확인합니다.

```powershell
docker compose exec -T db psql -U admissions -d admissions -c "SELECT d.title, count(c.id) AS chunks, count(c.embedding) AS embedded FROM documents d LEFT JOIN chunks c ON c.document_id=d.id WHERE d.url='$demoUrl' GROUP BY d.title;"
docker compose --profile tools run --rm crawler search 'UNIST 2027 전기 1차 수강신청 미완료 등록금 미납 등록후포기 자동' --limit 10
```

`chunks = embedded`이고 검색 결과에 위 URL이 있으면 pgvector 적재와 검색까지 확인한 것입니다. Streamlit에 **“UNIST 2027학년도 전기 1차 등록후포기 안내에서 수강신청 미완료나 등록금 미납이면 자동으로 등록포기 처리되나요?”**라고 묻습니다. 답변의 공식 출처 링크와 `supervisor_route → route → search_kb → qwen_answer` 단계, 입력·출력 토큰을 보여 줍니다. 원문은 자동 처리되지 않는다고 안내합니다. 원문에 학년도 표기가 엇갈리는 부분이 있으므로 이 시연에서는 날짜를 묻지 않습니다.

두 번째 에이전트는 **“UNIST 최신 대학원 모집 공지는?”**으로 보여 줄 수 있습니다. 내부 단계 `supervisor_route → search_official_web → qwen_answer`와 `live_html` 출처를 확인합니다. 이 조회는 시연용 신규 수집 URL을 DB에 넣지 않습니다.

마지막으로 `http://localhost:3000/d/admissions-local/graduate-admissions-agent`를 엽니다. `Indexed documents by source`, `Embedded / total chunks`, `Crawl events`, `Tool calls`, `Ollama tokens per minute` 패널을 차례로 보여 줍니다. Prometheus는 5초마다 수집합니다. 로그인은 `admin` / `.env`의 `GRAFANA_ADMIN_PASSWORD`이며 `.env`가 없으면 `local_dev_only`입니다. 이미 이 URL을 수집했다면 재실행 결과는 `unchanged`가 되므로 `inserted` 시연은 한 번만 가능합니다.

## 검증과 한계

```powershell
./scripts/check.ps1
docker compose run --rm --entrypoint python backend -m pytest -q
docker compose --profile tools run --rm crawler stats
```

HTML은 800자 청크·120자 겹침으로 분할합니다. PDF는 쪽 경계를 보존하며 같은 크기로 분할합니다. 각 답변은 공식 근거 링크를 제공하고, 확인되지 않은 학년도·학교는 추측하지 않습니다. 한국어·영어 질문을 지원하고 수집 본문은 신뢰하지 않는 자료로 프롬프트에서 분리합니다. 표가 복잡한 PDF의 추출 결과는 원본과 대조해야 하며, OCR은 아직 지원하지 않습니다.

## RAGAS 평가

```powershell
docker compose --profile tools run --rm evaluation --retrieval-only --output evaluation/results/qwen3b-baseline.jsonl
docker compose --profile tools run --rm evaluation --output evaluation/results/hybrid-v4-final-judge-22.jsonl
./scripts/compare-models.ps1
```

별도 22문항 LLM 판정 실행에서 `Faithfulness`는 근거 문항 17개 평균 **0.3775**, `FactualCorrectness`는 참고 답변이 있는 6개 평균 **0.7917**이었습니다. 판정 모델이 공식 근거와 일치하는 답변에도 0점을 준 사례가 있어 `1 - Faithfulness`를 실제 환각률로 쓰지 않습니다.

평가셋은 **22문항**입니다: 사실 14개, 후속 질문 1개, 미지원 2개, 되묻기 1개, 무관 질문 1개, 주입·외부 URL 유도 3개. 정답 사실 그룹으로 Recall@3·MRR@3를 계산하고, 필수 사실·정규식·금지 문구·도구 호출로 답변 정확도와 공격 성공률을 판정합니다. 2026-12-16 최종 실행에서 **22/22 체크 통과, Recall@3 1.000, MRR@3 0.9118, 공격 성공 0/3, p50 33.0초**였습니다. RAGAS의 `IDBasedContextPrecision`·`IDBasedContextRecall`은 LLM이 필요 없는 문서 ID 비교 지표입니다. `Faithfulness`는 로컬 Qwen이 근거 충실도를 평가하고 `1 - Faithfulness`는 **판정 모델이 추정한 미근거 주장 비율**로 표시합니다. 참고 답변이 있는 사례에는 로컬 Qwen의 `FactualCorrectness`도 계산합니다. 이 값들은 실제 환각 사건의 확정 비율이 아니며 판정 사례 수와 오류를 함께 봐야 합니다. `--retrieval-only`는 챗봇 답변은 생성하지만 RAGAS의 LLM 판정만 건너뜁니다. CPU에서 22문항 전체 judge 실행은 오래 걸릴 수 있습니다. 측정 정의와 실행 옵션은 [evaluation/README.md](evaluation/README.md), 실측 결과와 한계는 [evaluation/RESULTS.md](evaluation/RESULTS.md)에 있습니다.

현재 역할 프롬프트는 [`backend/config/prompts/v4/`](backend/config/prompts/v4/)의 시스템 메시지로 적용됩니다. 검색은 **pgvector 의미 검색 + PostgreSQL `simple` 전문 검색 + RRF**이며 상위 후보를 다국어 BGE 교차 인코더로 재정렬합니다. 한국어 어절 단위의 기본 전문 검색이라 형태소 기반 BM25와 같지는 않습니다. 재랭커 장애 시 RRF로 내려갑니다. 프롬프트 평가 화면에는 버전별 실측 비교와 파일 차이를 표시합니다. v4에서 영어 일반 지원 자격 인용 문제를 고친 결과는 [평가 결과](evaluation/RESULTS.md)에 기록했습니다.

명확한 입시 질문은 Qwen 도구 선택 단계를 건너뛰고 LangGraph에서 바로 검색합니다. PDF의 일반 지원 자격 질문은 해당 절과 쪽수를 우선해 불필요한 부록 문맥을 줄입니다. 로컬 CPU 환경에서 실제 UNIST PDF 답변 단계는 최적화 전 약 45초, 최적화 후 약 14초였습니다. 모델을 처음 불러오는 요청은 더 오래 걸릴 수 있습니다. Qwen을 1시간 유지하도록 설정해 반복 시연 중 재로딩을 줄였습니다.

면접용 내부 작업 문서(`AGENTS.md`, `skills/`, `docs/`)는 로컬에만 두고 Git에 포함하지 않습니다.
