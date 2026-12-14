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
- **도구:** `search_kb`(벡터 검색), `search_official_web`(공식 사이트 최근 공지 실시간 조회), `refresh_official_page`(허용된 공지 재수집·임베딩), `get_system_status`(읽기 전용 상태). 도구 이유·검색 점수·토큰·지연을 DB와 UI에 기록합니다. 실시간 조회는 DB를 수정하지 않습니다.
- **프론트:** Streamlit은 FastAPI만 호출합니다. 대화, 출처 링크, PDF 쪽수, 도구 단계와 토큰 수를 표시합니다. 크롤러와 DB 접근 코드는 프론트에 없습니다.
- **수집:** 현재 로컬 볼륨 검증 기준으로 세 도메인의 HTML 공지 79건과 공식 모집요강 PDF 3건을 색인했습니다. 청크 286개가 모두 로컬 임베딩돼 있습니다. UNIST HTML 공지 1건은 면접에서 신규 수집을 시연할 수 있도록 미색인 상태로 남겼습니다. 새로 복제한 저장소에서는 아래 수집 명령을 실행해야 이 데이터가 생성됩니다.
- **모니터링:** `/metrics` → Prometheus → Grafana. Qwen 입력·출력 토큰, 호출 시간, 도구 선택·지연, 크롤링 결과, 문서·청크 수, 백엔드 컨테이너 CPU·메모리를 표시합니다. 현재 Ollama에서 측정된 GPU 할당은 0이며 GPU 사용률을 추정해 표시하지 않습니다.
- **평가:** `evaluation/`에서 실제 API 답변과 검색 출처를 RAGAS로 평가합니다. 기본 실행은 정답 PDF 쪽의 검색 순위(`IDBasedContextPrecision`), `--judge`는 로컬 Qwen의 faithfulness 판정을 추가합니다.

## Qwen 프롬프트 버전

에이전트의 도구 선택·답변·지원 자격 형식·학위 번역 보조 문구와 Qwen 도구 설명은 [`backend/config/prompts/v1/`](backend/config/prompts/v1/)에 분리되어 Git으로 관리합니다. 기본 버전은 `.env.example`의 `PROMPT_VERSION=v1`입니다. 백엔드는 시작할 때 해당 버전을 읽고 누락·잘못된 버전이면 오류를 냅니다. 현재 버전은 Streamlit 사이드바와 답변의 `qwen_answer` 단계에 표시됩니다. 명확한 입시 질문은 성능을 위해 도구 선택용 Qwen 호출을 건너뛰지만 답변 프롬프트는 사용합니다.

프롬프트를 바꿀 때는 `v1`을 덮어쓰지 말고 `v2` 폴더에 파일 전체를 복사해 편집하고, `.env`의 `PROMPT_VERSION=v2`로 바꾼 뒤 `docker compose up -d --force-recreate backend`를 실행합니다. 새 버전과 평가 결과를 함께 커밋하면 답변 변화를 추적할 수 있습니다. RAGAS judge의 내부 프롬프트는 이 폴더가 아니라 고정된 `ragas==0.3.9` 패키지가 관리합니다.

## 실행

Docker Desktop이 실행 중이어야 합니다. 저장소 루트에서:

```powershell
Copy-Item .env.example .env
docker compose up -d --build db ollama backend frontend prometheus grafana
docker compose exec -T ollama ollama pull bge-m3
docker compose exec -T ollama ollama pull qwen2.5:3b
docker compose --profile tools run --rm crawler crawl --source all --pages 7
docker compose --profile tools run --rm crawler embed
docker compose --profile tools run --rm pdf_ingest ingest
./scripts/check.ps1
```

이미 볼륨에 데이터와 모델이 있으면 수집·모델 다운로드는 다시 할 필요가 없습니다. 수집과 PDF 명령은 재실행 시 내용 해시를 비교해 변경 없는 파일을 건너뜁니다. `docker compose down`은 데이터를 보존합니다. `down -v`는 PostgreSQL·Ollama·Grafana 데이터를 삭제하므로 사용하지 마세요.

| 화면 | 로컬 주소 |
| --- | --- |
| 채팅 | http://localhost:8501 |
| API 문서 | http://localhost:8000/docs |
| Grafana | http://localhost:3000 (`admin` / `.env`의 `GRAFANA_ADMIN_PASSWORD`, 예제 기본값 `local_dev_only`) |
| Prometheus | http://localhost:9090 |

예제 `.env.example`의 PostgreSQL 비밀번호는 `admissions_dev_only`, Grafana 관리자 비밀번호는 `local_dev_only`입니다. 실제 값은 복사한 `.env`에서 바꿀 수 있으며 `.env`는 Git에서 제외됩니다. Streamlit 채팅에는 로그인 기능이 없습니다.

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
  PORTS --> LLM[Local Ollama Qwen / BGE-M3]
  PORTS --> CRAWL[HTML + curated PDF ingestion]
  API --> METRICS[Prometheus /metrics]
  METRICS --> GRAFANA[Grafana]
```

`backend/admissions/domain`에는 모델·포트·순수 날짜 파서가, `application`에는 LangGraph 흐름이, `infrastructure`에는 DB·Ollama·HTML/PDF 수집과 계측이, `interfaces`에는 API·CLI가 있습니다. `frontend/app.py`는 백엔드 API 클라이언트입니다.

| 폴더 | 역할 |
| --- | --- |
| `backend/` | API, 에이전트, 수집·PDF 파이프라인, DB 마이그레이션 |
| `frontend/` | Streamlit 화면과 API 클라이언트 |
| `evaluation/` | RAGAS 평가 사례·실행기·별도 이미지 |
| `ops/` | Prometheus·Grafana 설정 |
| `scripts/`, `tests/` | 실행 점검·단위 테스트 |

## URL 갱신과 PDF

“UNIST 최신 대학원 공지는?”처럼 최신성을 명시하면 `search_official_web`이 해당 학교의 공식 공지 목록 첫 페이지와 최근 상세 공지를 요청 당시 읽습니다. 출처는 `live_html`로 표시되고 이 읽기 전용 조회는 DB에 넣거나 임베딩하지 않습니다. 학교명을 넣어야 하며 세 승인 도메인만 조회합니다. 이는 범용 웹 검색이나 Tavily 연동이 아닙니다.

`refresh_official_page`는 사용자가 갱신을 명시하고 **이미 색인됐거나 `backend/config/sources.yaml`에 시연용으로 허용된 공식 공지 URL**을 제공하면, 그 페이지 한 건을 `robots.txt`·도메인·경로 검사와 요청 간격을 거쳐 다시 읽습니다. 변경된 청크만 다시 임베딩합니다. 같은 턴의 근거 목록에는 갱신한 URL을 넣습니다. 일반 질문은 저장된 지식베이스를 검색합니다. 자동 갱신 일정은 없습니다.

PDF는 HTML 크롤러와 별도 파이프라인입니다. `backend/config/pdf_manifest.yaml`에 승인된 **서울대 2027 전기, UNIST 2027 전기 1차·2차** PDF만 적었습니다. 20MB·60쪽 상한, HTTPS/도메인/robots 검사, 본문 텍스트 품질 검사를 거친 뒤 쪽수와 전형 구분을 붙여 색인합니다. 스캔 PDF처럼 텍스트가 부족한 문서는 거절하고 OCR 검토 대상으로 남깁니다. 고려대 첨부 경로 `/ft_board/`는 robots 제한 때문에 PDF 대상으로 넣지 않았습니다.

```powershell
docker compose --profile tools run --rm pdf_ingest list
docker compose --profile tools run --rm pdf_ingest ingest --round unist-2027-spring-2
```

## 면접 시연: 신규 공지 → 임베딩 → 답변 → Grafana

아래 URL은 시연용으로 허용된 UNIST 공식 공지입니다. 현재 로컬 DB에는 넣지 않아 `inserted`를 보여 줄 수 있습니다. 면접 전에 전체 HTML 크롤러를 다시 실행하면 이 공지가 먼저 색인될 수 있으므로 시연 전에는 `crawler crawl`을 실행하지 마세요.

```powershell
$demoUrl = 'https://adm-g.unist.ac.kr/admg/community/notice.do?mode=view&articleNo=308605'
docker compose up -d db ollama backend frontend prometheus grafana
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
docker compose --profile tools run --rm evaluation
docker compose --profile tools run --rm evaluation --judge --limit 1
```

기본 사례 2개는 UNIST 2027 전기 1차 모집요강 4쪽의 일반 자격을 한국어·영어로 묻습니다. 기본 점수는 검색 근거의 PDF 쪽 식별자를 참조 정답과 비교하고, 답변에 석사·박사 학위 조건이 각각 있는지도 검사합니다. 로컬 실행에서는 두 사례 모두 `context_precision=1.0`과 필수 사실 검사를 통과했습니다. `--judge`는 같은 로컬 `qwen2.5:3b`를 RAGAS 평가 모델로 사용해 답변의 근거 충실도를 판정합니다. 실제 실행에서는 한국어 0.0, 영어 0.333으로 나왔지만 원문과 답변 대조 결과와 어긋나므로 **실험용 점수**로만 취급합니다. CPU에서는 평가에 1분가량 걸릴 수 있습니다. 평가는 수집된 DB가 필요하며, 이 작은 평가셋은 일반적 품질을 보증하지 않습니다.

명확한 입시 질문은 Qwen 도구 선택 단계를 건너뛰고 LangGraph에서 바로 검색합니다. PDF의 일반 지원 자격 질문은 해당 절과 쪽수를 우선해 불필요한 부록 문맥을 줄입니다. 로컬 CPU 환경에서 실제 UNIST PDF 답변 단계는 최적화 전 약 45초, 최적화 후 약 14초였습니다. 모델을 처음 불러오는 요청은 더 오래 걸릴 수 있습니다. Qwen을 1시간 유지하도록 설정해 반복 시연 중 재로딩을 줄였습니다.

면접용 내부 작업 문서(`AGENTS.md`, `skills/`, `docs/`)는 로컬에만 두고 Git에 포함하지 않습니다.
