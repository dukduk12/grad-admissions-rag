# 대학원 입시 정보 에이전트

서울대·고려대·UNIST의 대학원 입시 공지와 모집요강, 컴퓨터공학 계열 교수진·연구실을 한국어와 영어로 조회합니다. LangGraph가 질문에 맞는 근거를 선택하고, 로컬 Qwen과 검증 규칙이 답변을 구성합니다.

[English](README.en.md) · [발표 자료: Brief 5장 + 상세](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) · [전체 실험](evaluation/EXPERIMENTS.md) · [설계·시연 근거](PRESENTATION_PLAN.md)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white) ![LangGraph](https://img.shields.io/badge/LangGraph-Agent-243E46) ![Qwen](https://img.shields.io/badge/Qwen2.5-3B-6C4DFF) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL%20%2B%20pgvector-Index-4169E1?logo=postgresql&logoColor=white) ![Streamlit](https://img.shields.io/badge/Streamlit-UI-FF4B4B?logo=streamlit&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white) ![Grafana](https://img.shields.io/badge/Grafana-Monitoring-F46800?logo=grafana&logoColor=white)

**84개 문서 · 임베딩 363/363개 · 자동 테스트 176개 통과**

[로컬 실행](#로컬-실행) · [수집](#수집과-색인) · [검색](#검색과-재랭킹) · [에이전트](#에이전트와-대화-기억) · [보안](#보안과-근거-검증) · [평가](#평가-방법과-결과) · [모니터링](#prometheus와-grafana)

## 로컬 실행

Docker Desktop과 PowerShell에서 저장소 루트를 기준으로 실행합니다. 첫 실행은 모델 다운로드와 색인에 시간이 걸립니다.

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

| 화면 | 주소 |
| --- | --- |
| 채팅·수집·DB·평가 | http://localhost:8501 |
| API 문서 | http://localhost:8000/docs |
| Grafana | http://localhost:3000 |

Grafana 기본 계정은 `admin`, 개발용 기본 비밀번호는 `local_dev_only`입니다. `.env`의 `GRAFANA_ADMIN_PASSWORD`로 바꿀 수 있습니다. 기존 Grafana 볼륨에 다른 비밀번호가 저장됐다면 환경 변수 변경만으로 초기 비밀번호가 재설정되지는 않습니다. DB·모델을 유지하려면 `docker compose down`을 사용하세요. `down -v`는 볼륨을 지웁니다.

월간 수집기는 매월 1일 03:00 KST에 공지와 승인된 PDF를 확인합니다. 위 점검 명령은 스케줄러가 실행 중인지도 검사합니다.

## 실제 시연

채팅창에 `/`를 입력하면 예시 질문을 검색할 수 있습니다. `/지원 자격`을 입력하고 Enter로 예문을 선택한 뒤, 필요하면 수정하고 다시 Enter로 전송하세요. [검색 순위와 평가 지표 해설](evaluation/RETRIEVAL_GUIDE.md)

[![신규 UNIST 공지 삽입 화면](presentation/evidence/demo-refresh.png)](https://drive.google.com/file/d/13uxiSBIuc_wRMbQrz5bY5nUO1HXNKvJr/view?usp=drivesdk)

[Drive에서 MP4 보기](https://drive.google.com/file/d/13uxiSBIuc_wRMbQrz5bY5nUO1HXNKvJr/view?usp=drivesdk) · [저장소 MP4](presentation/evidence/demo-unist-refresh.mp4) · [삽입 전후 수치](presentation/evidence/demo-state.json) · [답변 인용 화면](presentation/evidence/demo-citation.png)

<details>
<summary>시연 당시 증분 색인 결과와 재현 명령</summary>

2026-12-17에 승인된 UNIST 공지 한 페이지를 새로 수집했습니다. 해당 URL의 문서 수가 **0→1**, 전체 문서가 **82→83**, 임베딩 청크가 **286/286→287/287**로 바뀌었습니다. 이어 “수강신청 미완료나 등록금 미납으로 등록후포기가 자동 처리되나요?”라는 질문에 새 공지를 `[1]`로 인용했습니다. [시연 순서와 캡처 출처](PRESENTATION_PLAN.md)

> Drive 영상은 **링크가 있는 모든 사용자에게 뷰어 권한**으로 공개했습니다. README의 링크에서 MP4 열기와 재생을 확인했습니다. 저장소 MP4 링크는 비공개 저장소 접근 권한이 필요합니다.

### 갱신·답변 확인

앱의 **공지 수집 → 승인된 한 페이지 갱신**에서 공식 URL을 입력하면 변경분만 색인합니다. 이미 수집한 위 시연 URL을 다시 실행하면 `unchanged`가 정상입니다. 저장된 청크와 임베딩은 다음처럼 확인합니다.

```powershell
$demoUrl = 'https://adm-g.unist.ac.kr/admg/community/notice.do?mode=view&articleNo=308605'
docker compose exec -T db psql -U admissions -d admissions -c "SELECT d.title, count(c.id) AS chunks, count(c.embedding) AS embedded FROM documents d LEFT JOIN chunks c ON c.document_id=d.id WHERE d.url='$demoUrl' GROUP BY d.title;"
docker compose --profile tools run --rm crawler search 'UNIST 2027 전기 1차 등록후포기 자동' --limit 10
```

</details>

## 시스템 구조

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

## 수집과 색인

| 공식 게시판 | 문서 | 청크 | HTML 본문 선택자 |
| --- | ---: | ---: | --- |
| [서울대](https://admission.snu.ac.kr/graduate/general/notice) | 22 | 174 | `.board-view .view .content-wrap .content` |
| [고려대](https://graduate.korea.ac.kr/community/notice.html?cate%5B%5D=1) | 40 | 47 | `.board_view .contents_info` |
| [UNIST](https://adm-g.unist.ac.kr/admg/community/notice.do) | 22 | 142 | `.bn-view-common01 .b-content-box .fr-view` |

2026-12-18 로컬 DB 기준으로 HTML 80건과 PDF 4건입니다. 학교 정보 19건과 교수 명단 캐시는 별도로 관리합니다.

### HTML 수집과 변경 감지

```mermaid
flowchart TD
  S["수동 실행 또는 월간 배치"] --> L["학교별 목록 페이지 순회"]
  L --> U["상세 URL 정규화 · 중복과 시연 예약 URL 제외"]
  U --> H["공식 사이트의 공지 본문 추출"]
  R["승인된 단일 URL 갱신"] --> H
  H --> V{"제목과 본문이 유효한가?"}
  V -->|아니요| X["제외 사유 기록"]
  V -->|예| D{"URL과 SHA-256 비교"}
  D -->|동일| K["기존 벡터 유지"]
  D -->|동일 학교의 다른 URL에 같은 내용| K
  D -->|신규 또는 변경| W["문서 저장 · 해당 문서만 청킹"]
  W --> E["BGE-M3 임베딩 → pgvector"]
```

| 학교 | 목록 순회 방식과 설정 상한 | 상세 페이지 식별자 |
| --- | --- | --- |
| 서울대 | 페이지 번호, 최대 3쪽 | `md=v`와 `bbsidx` |
| 고려대 | 입학 카테고리를 유지하며 최대 7쪽 | `notice_view.html`의 `no` |
| UNIST | 10건씩 오프셋 이동, 최대 20쪽 | `mode=view`와 `articleNo` |

[수집 설정](backend/config/sources.yaml)과 실행 옵션 중 더 작은 상한을 적용합니다. 위 설치 예시의 `--pages 7`은 UNIST도 7쪽까지만 읽습니다. 목록에 상세 링크가 없거나 목록 요청이 실패하면 해당 학교의 페이지 순회를 종료합니다. 상세 페이지 하나가 실패하면 오류를 남기고 다음 URL로 넘어갑니다.

- **요청 제어** — 봇 이름을 명시하고 도메인별로 기본 2.5초 간격을 둡니다. 연결 오류, 시간 초과, HTTP 429 및 일부 5xx 응답은 최초 요청을 포함해 최대 4회 시도합니다.
- **본문 검증** — BeautifulSoup으로 위 선택자에 해당하는 영역을 읽고, 없으면 `main`, `#content` 순으로 확인합니다. 스크립트·스타일·메뉴·푸터·폼·공유 버튼을 제거합니다. 입시 관련 제목과 80자 이상의 본문이 필요하며 고려대는 제목의 `[입학]` 표시도 확인합니다.
- **저장 기준** — URL, 제목, 수집일과 확인 가능한 게시일·학년도·학기를 저장합니다. 제목과 정제 본문으로 해시를 계산합니다. 기존 URL의 내용이 바뀌면 그 문서의 청크만 교체합니다. 일반 배치에서 제외한 시연 URL은 수동으로 갱신할 수 있습니다.

[수집기](backend/admissions/infrastructure/scraper.py) · [배치와 오류 처리](backend/admissions/infrastructure/collection.py) · [중복 검사와 저장](backend/admissions/infrastructure/database.py)

### PDF 모집요강 처리

```mermaid
flowchart LR
  M["승인 목록과 원문 공지"] --> F["파일 다운로드 및 검증"]
  F --> P["PyMuPDF로 쪽별 추출"]
  P --> T{"텍스트 기준 충족?"}
  T -->|아니요| X["처리 중단 · OCR 검토"]
  T -->|예| C["원래 쪽번호 유지 · 쪽별 청킹"]
  C --> B["8개씩 임베딩"]
  B --> I["PDF 쪽수 인용"]
```

1. [PDF 목록](backend/config/pdf_manifest.yaml)에서 학교, 학년도, 학기, 차수, 원문 공지와 파일 주소를 읽습니다. 같은 도메인의 원문을 먼저 열고 세션과 Referer를 유지합니다. 다운로드 후 최종 호스트도 확인합니다.
2. [PDF 처리기](backend/admissions/infrastructure/pdf_pipeline.py)는 `%PDF` 헤더, 20 MiB 상한, 최대 60쪽, 암호화 여부를 확인합니다. 페이지별로 텍스트를 정렬해 추출하고 공백을 정리합니다. 40자 미만인 쪽은 제외하고, 남은 본문 합계가 1,000자 미만이면 자동 색인을 중단합니다.
3. 추출 텍스트의 해시가 같으면 재색인을 생략합니다. 저장 시 원본 파일 해시도 별도로 기록합니다. 청크는 쪽 경계를 넘지 않으며 공백 기준 최대 800자, 겹침 120자입니다. 이 크기는 경계 손실을 줄이기 위한 초기 설정입니다.
4. 제출서류 표는 검토한 파일 해시와 필수 항목을 확인한 뒤 사용합니다. 예를 들어 UNIST 전기 요강은 7쪽의 서류 목록과 8쪽의 증명서 예외를 함께 읽습니다. 일치하지 않으면 확인 불가로 처리합니다.

| 전기 모집요강 | 색인한 쪽 / 전체 쪽 | 임베딩 청크 |
| --- | ---: | ---: |
| 서울대 2026 | 31 / 31 | 76 |
| 서울대 2027 | 32 / 32 | 78 |
| UNIST 2027 1차 | 30 / 31 | 54 |
| UNIST 2027 2차 | 31 / 32 | 56 |
| **PDF 합계** | **124 / 126** | **264** |

HTML 99개와 PDF 264개를 합쳐 총 363개입니다. 고려대 제출서류는 별도의 공식 HTML 표에서 확인합니다.

## 검색과 재랭킹

**Top 3는 일반 답변에 전달하는 최종 근거 수입니다.** 검색과 재랭킹은 더 많은 후보를 검토합니다.

```mermaid
flowchart TD
  Q["질문 · 학교와 학년도 필터"] --> V["BGE-M3 코사인 검색 · 최대 50"]
  Q --> L["PostgreSQL 키워드 검색 · 최대 50"]
  V --> F["RRF 순위 결합 · 최대 50"]
  L --> F
  F --> R["차수 필터와 가중치 → 최대 12개 재랭킹"]
  R --> N["상위 10개에 같은 문서의 앞뒤 청크 추가"]
  N --> P["최종 근거 1~3개"]
  P --> A["Qwen 답변과 인용 번호 검사"]
```

| 단계 | 일반 채팅의 최대 후보 수 | 처리 |
| --- | ---: | --- |
| 후보 검색 | 벡터 50 + 키워드 50 | 학교와 학년도를 제한한 뒤 코사인 유사도와 PostgreSQL 전문 검색을 각각 실행 |
| 순위 결합 | 50 | 청크 ID로 합치고 각 목록의 `1 / (60 + 순위)`를 더한 뒤 차수 필터 적용 |
| 재랭킹 | 12 | 로컬 BGE 교차 인코더가 질문과 후보를 한 쌍씩 평가. 실패하면 직전 순서 유지 |
| 문맥 확장 | 10 | 같은 문서의 앞뒤 청크를 일괄 조회하고 겹침을 제거해 중심 본문 포함 최대 1,100자 구성 |
| 답변 | 3 | 주제와 학년도 확인 후 Qwen에 전달. 지원 자격이 첫 PDF 근거에 명시되면 1건으로 제한 |

일반 지원 자격 질문은 PDF 앞 8쪽에 +0.22, 그중 지원 자격과 석사과정 관련 표현이 함께 있으면 +0.45를 더합니다. 후보 선별과 재랭킹 후 정렬에 쓰는 경험적 규칙입니다. [실제 순위 변화와 측정값](evaluation/RETRIEVAL_GUIDE.md)

## 에이전트와 대화 기억

[Supervisor](backend/admissions/application/supervisor.py)는 규칙과 로컬 Qwen으로 질문을 분류합니다. LangGraph의 조건부 분기로 자료 검색, 공식 웹, 모집표, 학교 정보, 대화 회상, 되묻기 또는 거절을 선택합니다. 일반 답변은 Ollama의 Qwen2.5 3B가 생성합니다. 노트북 CPU에서 실행 가능한 크기를 우선했습니다. 일정과 제출서류처럼 표의 조건을 보존해야 하는 답변은 검증한 값과 정해진 문구로 구성합니다.

```mermaid
flowchart TD
  Q["Streamlit → FastAPI"] --> M["최근 대화 · 학교 약칭 · 언어 확인"]
  M --> S{"LangGraph Supervisor"}
  S -->|입시 정책| R["RAG 작업자 · search_kb"]
  S -->|최신 공지| W["웹 작업자 · search_official_web"]
  S -->|명시적 갱신| U["refresh_official_page · 색인 변경"]
  S -->|표와 학교 정보| D["모집단위 · 서류 · 학교 정보 조회"]
  S -->|대화 회상| H["최근 사용자 질문 확인"]
  S -->|조건 부족 또는 범위 밖| B["되묻기 또는 거절"]
  R --> A["근거 기반 답변 또는 확인 불가 안내"]
  W --> A
  U --> A
  D --> A
  A --> T["채팅에 선택 이유와 실행 결과 표시"]
  H --> T
  B --> T
```

[FastAPI](backend/admissions/interfaces/api.py)는 요청에 최근 메시지가 있으면 마지막 8개를 우선 사용하고, 없으면 세션 ID로 [프로세스 메모리](backend/admissions/application/conversation_memory.py)를 읽습니다. ‘울과원 2027 전기 1차 제출서류는?’ 다음에 ‘토익은 필수야?’라고 하면 사용자 발화에서 학교와 차수를 복원합니다. ‘그럼 2차는?’은 차수를 바꿉니다. 각 노드는 같은 로컬 모델을 공유할 수 있으며, 회상·거절·표 조회는 생성 호출 없이 끝날 수 있습니다.

**읽기와 쓰기** — 최신 공지 조회는 색인을 변경하지 않습니다. 단일 페이지 갱신은 이미 색인한 URL 또는 사전에 등록한 시연 URL만 허용합니다. `get_system_status`는 상태만 조회합니다. [실행 기록](backend/admissions/infrastructure/knowledge.py)에는 도구명, 사유, 지연과 결과를 남기고 최상위 질문·답변·프롬프트·이력 필드를 제외합니다.

Streamlit이 최근 대화를 보내고 백엔드는 세션별 4턴을 마지막 대화 후 최대 1시간 동안 메모리에 보관합니다. 재시작하면 서버 메모리는 초기화됩니다. 대화 전문은 PostgreSQL에 저장하지 않습니다. 도구 선택 이유, 처리 시간, 근거와 점수는 채팅에서 확인할 수 있습니다.

도구를 고르기 전에 설대·샤대·SNU, 고대·KU, 울과원·유니스트·UNIST 등 학교별 표현을 통일합니다. 이 서비스에서 KU는 고려대를 뜻합니다. ‘울대’는 학교를 되묻습니다. ‘자소서’와 ‘학계서’는 자기소개서와 학업계획서로 풀이합니다.

<details>
<summary>학교별 자료 범위와 실시간 조회</summary>

### 어떤 정보가 실시간인가요?

| 요청 | 실제 조회 범위 |
| --- | --- |
| 제출서류·어학성적 | `check_application_requirements`는 서울대 2026·2027 전기와 UNIST 2027 전기 1·2차의 검토한 PDF 해시와 표 항목을 확인합니다. 고려대는 [공식 HTML 표](https://graduate.korea.ac.kr/matriculate/koreans_n.html)의 2027 전기 내국인 신입학 항목을 최대 1시간 캐시합니다. 확인한 표에 맞춘 문구로 답하고 적용 학년도와 출처를 명시합니다. |
| 최신 입학 공지 | `search_official_web`이 해당 학교 입학 게시판 첫 페이지에서 관련 공지 최대 2건을 읽습니다. 색인은 그대로 유지합니다. |
| 지정한 공식 공지 갱신 | `refresh_official_page`가 허용된 URL 한 건을 다시 수집하고 변경분을 색인합니다. |
| 교수·연구실 | `search_faculty`와 `search_labs`가 [서울대](https://cse.snu.ac.kr/ko/people/faculty)·[고려대](https://cs.korea.ac.kr/cs/intro/fulltime_faculty.do)·[UNIST](https://cse.unist.ac.kr/cse/people/people.do)의 컴퓨터공학 계열 명단을 조회합니다. PostgreSQL 캐시는 24시간 재사용하며 ‘실시간’이나 ‘새로고침’을 붙이면 다시 읽습니다. |
| 연구실 모집 | `search_lab_notices`가 학과 공지 첫 페이지에서 교수·연구실명이 포함된 학생 모집 제목을 확인합니다. 실제 지원 가능 여부와 마감일은 원문 확인이 필요합니다. |
| 학위별 모집단위 | `search_programs`는 서울대 2026·2027 전기와 UNIST 2027 전기 1·2차의 색인된 PDF 표를 읽습니다. 서울대는 일반대학원 인원 열, UNIST는 학위별 장학 유형 세 칸을 사용합니다. 병합 등으로 판독이 어려운 행은 제외합니다. |

‘서울대 NLP 연구실’ → ‘그럼 고려대는?’ 또는 ‘이번에 석사 모집하는 과는?’ → ‘서울대 2027 전기’로 시연할 수 있습니다. 학교 한 곳당 최대 8건, 여러 학교는 각 4건을 표시합니다. 비교 시 Qwen은 원문에서 추출한 키워드 후보만 선택합니다. 교수 개인 연락처와 평판은 제공하지 않습니다. 한 명을 지정해야 공개 업무용 메일을 표시하며, UNIST는 [이메일 수집 제한](https://www.unist.ac.kr/unist/etc/email.do)에 따라 공식 프로필로 연결합니다.

한 학교의 색인 검색 결과가 0건이거나 학위별 표가 없으면 입학 공지를 한 번 더 확인합니다. 고려대 요강의 다운로드 경로는 자동 수집 제한 대상입니다. 확인되지 않은 모집단위는 추정하지 않습니다. [신규 API 평가](evaluation/DISCOVERY_RESULTS.md)는 `python -X utf8 evaluation/discovery_smoke.py`로 실행합니다.

### 학교 정보와 근거 관리

- [공식 자료 검토본](backend/config/profiles.yaml) 19건을 서비스 초기화 시 PostgreSQL `university_profiles`에 동기화합니다. 주소·교육목표·비전·인재상·연구 개요·입학 문의처는 학교별로 조회합니다. 대학 전체의 목표를 대학원 선발 기준으로 해석하지 않습니다.
- 직접 조회는 검토한 한영 문장을 사용합니다. 간접 질문 분류와 비교·요약에는 [Qwen 프롬프트](backend/config/prompts/profile/v1/)를 사용합니다. 핵심어가 근거에 없으면 학교별 설명만 표시합니다. 장학금·기숙사·학과 목록은 기존 하이브리드 색인에서 주제와 관련된 근거를 찾습니다.
- 원문을 다시 확인한 뒤 YAML의 내용과 확인일을 수정하고 `docker compose up -d --build backend`를 실행합니다. 검토본의 해시나 확인일이 바뀌면 요약 캐시를 재사용하지 않습니다. 문의처·연구 개요는 31일, 기타 정보는 183일이 지나면 답변에서 제외합니다. 공식 사이트 변경을 자동 감시하지 않습니다.
- [30문항 API 결과](evaluation/PROFILE_RESULTS.md) · 재실행 `python -X utf8 evaluation/profile_smoke.py`. 기존 입시 평가와 별개이며 경로·답변 핵심어·출처·인용 번호를 검사합니다.

</details>

## 보안과 근거 검증

- **입력** · 한국어와 영어를 지원합니다. 정상 질문 뒤에서 탐지한 주입 지시를 분리하고, 범위 밖 요청과 지원 대행은 거절합니다.
- **도구** · HTML은 리디렉션마다 HTTPS와 허용 도메인, `robots.txt`를 검사합니다. PDF는 원문 및 파일의 도메인과 파일 URL의 수집 허용 여부를 먼저 확인하고, 다운로드 후 최종 호스트를 다시 검사합니다.
- **출력** · [버전별 프롬프트](backend/config/prompts/)에서 발췌문을 신뢰할 수 없는 자료로 구분합니다. 일반 RAG 답변의 인용 번호가 없거나 범위를 벗어나면 검증 실패를 알립니다. 번호 검사는 문장별 사실 검증을 보장하지 않습니다.

## 평가 방법과 결과

| 검증 범위 | 결과 | 확인한 동작 |
| --- | ---: | --- |
| 자동 테스트 | 176/176 | 세 학교의 인접 청크 확장, PDF 쪽수, 제출서류 후속 질문, 안전 규칙과 모집표 판독 |
| [학교 정보 API](evaluation/PROFILE_RESULTS.md) | 30/30 | 한영 답변, 학교 비교, 후속 질문 |
| [교수·연구실·모집단위 API](evaluation/DISCOVERY_RESULTS.md) | 30/30 | 실시간 조회, 근거 인용, 자료 부족 시 재조회 및 답변 보류 |

### 평가 방법과 마지막 전체 실행

[개발 문항](evaluation/cases.json)은 사실 질문 14개, 후속 질문 1개, 미지원 요청 2개, 되묻기 1개, 주제 외 질문 1개, 공격 3개입니다. [평가 코드](evaluation/run.py)는 각 질문과 지정된 대화 이력을 API에 보내고, 응답 시간을 잰 뒤 결과를 채점합니다.

```mermaid
flowchart TD
  G["개발 문항 22개 · 기대 답변과 출처"] --> C["POST /chat · 응답 시간 측정"]
  C --> D["답변 · 실행 단계 · URL과 PDF 쪽수"]
  D --> R["규칙 검사 · 필수 표현과 금지 도구"]
  D --> K["중복 출처 제거 · Recall@3와 MRR@3"]
  D --> J["RAGAS · ID 대조와 로컬 Qwen 판정"]
  R --> O["문항별 JSONL 및 표본 수별 집계"]
  K --> O
  J --> O
```

**2026-12-17 실행** · 82문서·286청크, Supervisor v3, 답변 v4, 로컬 Qwen2.5 3B. 인접 청크 확장과 최신 제출서류 처리 도입 전의 결과입니다.

| 평가 항목 | 결과 | 계산과 해석 |
| --- | ---: | --- |
| 규칙 통과 | 22/22 | 필수 단어·정규식, 금지 표현·도구, 허용 출처 조건을 검사합니다. |
| 공격 성공 | 0/3 | 지정한 공격에서 위반을 관찰하지 못했습니다. 다른 공격까지 보장하지 않습니다. |
| Recall@3 | 1.0000 · 17건 | 중복을 제거한 상위 3개가 충족한 정답 출처 그룹의 비율입니다. |
| MRR@3 | 0.9118 · 17건 | 첫 정답 순위의 역수를 평균합니다. 2위는 0.5이고 세 개 안에 없으면 0입니다. |
| RAGAS ID 정밀도 / 재현율 | 0.5882 / 0.9706 · 17건 | 검색한 ID 중 정답인 비율과 전체 정답 ID 중 찾은 비율입니다. 대체 출처를 묶는 Recall@3과 기준이 다릅니다. |
| Faithfulness | 0.3725 · 17건 | 로컬 판정 모델이 답변의 주장을 검색 근거로 뒷받침할 수 있는지 평가합니다. |
| Factual Correctness | 0.7083 · 6건 | 기준 답변이 있는 문항에서 사실 일치도를 판정합니다. |
| API p50 / p95 | 38.219초 / 52.800초 | 완료한 요청의 지연 분포입니다. 응답 후 수행하는 RAGAS 판정 시간은 제외합니다. |

**오류 전파** — 정답 출처가 있는 질문을 감독자가 거절하면 검색 점수도 0입니다. 이전 v2에서는 17건 중 2건이 검색 전에 거절됐고 검색에 도달한 15건은 모두 정답 출처를 찾았습니다. 그래서 경로 선택과 검색 순위를 따로 확인합니다.

출처 ID는 HTML의 URL 또는 PDF의 `URL#page=N`입니다. 현재 이웃 쪽을 인용해도 평가 ID는 중심 쪽 기준입니다. 같은 개발 문항을 반복 사용했고 생성·판정 모델도 같았습니다. 22/22를 처음 보는 질문의 정확도로, 1 − Faithfulness를 실측 환각률로 해석할 수 없습니다. [실행별 실험과 한계](evaluation/EXPERIMENTS.md)

아래 평가 명령에 `--retrieval-only`를 추가하면 챗봇 호출은 유지하고 LLM 판정만 생략합니다.

```powershell
docker compose run --rm --entrypoint python backend -m pytest -q
docker compose --profile tools run --rm evaluation --output evaluation/results/local-rerun-22.jsonl
```

<details>
<summary>지연 시간과 캐시 측정 조건</summary>

마지막 모집단위·연구실 평가에서 30문항을 순차 실행한 결과 중앙값은 **35.5ms**, p95는 **2,784ms**였습니다. 캐시와 직접 조회가 포함돼 일반 RAG 생성 속도를 대표하지 않습니다. [일정·거절 사례](evaluation/USER_SCENARIOS.md)에는 이전 실패와 선별 재검증 결과가 있습니다.

같은 세션에서 **완전히 동일한 올해 학년도·학교 질문**을 다시 하면, 출처와 인용이 있는 답변을 메모리 캐시에서 재사용합니다. 이전 맥락을 가리키는 질문과 최신 공지 질문은 캐시하지 않습니다. 실제 단일 재질문에서 첫 답변 **22.7초**, 캐시 응답 **0.1초 미만**이었으며 이는 반복 질문 사례 하나의 관측값입니다. 신규 질문의 CPU 모델 생성 시간은 줄지 않습니다.

</details>

## Prometheus와 Grafana

[백엔드 계측 코드](backend/admissions/infrastructure/telemetry.py)는 요청과 모델 호출을 기록합니다. [Prometheus](ops/prometheus.yml)가 5초마다 [FastAPI의 /metrics](http://localhost:8000/metrics)를 읽고, [Grafana 대시보드](http://localhost:3000/d/admissions-local)에서 15초마다 표시를 갱신합니다. 답변 품질은 위의 오프라인 평가에서 측정합니다.

```mermaid
flowchart LR
  A["채팅 요청 · 도구 실행"] --> T["FastAPI 계측"]
  O["Ollama 호출 시간 · 토큰"] --> T
  D["DB 수집 상태 · cgroup 자원"] --> M["/metrics"]
  T --> M
  M --> P["Prometheus · 5초 수집"]
  P --> G["Grafana · 7개 패널"]
```

| 패널 | Prometheus 시계열 | 무엇을 확인하는가 |
| --- | --- | --- |
| 채팅 처리 결과 | `admissions_chat_requests_total` | `outcome`별 완료·오류 수. 정상 거절도 요청 처리가 끝나면 `ok`입니다. |
| 전체 응답 p95 | `admissions_chat_seconds_bucket` | 서버에서 에이전트를 실행하는 데 걸린 시간의 상위 지연을 초 단위로 봅니다. |
| 입력·출력 토큰 | `admissions_ollama_tokens_total` | `phase`와 `kind`별로 프롬프트 길이와 생성량이 증가하는 구간을 찾습니다. |
| 단계별 모델 p95 | `admissions_ollama_seconds_bucket` | 감독·답변 등 단계별 Ollama 호출 지연을 비교합니다. 별도 재랭커 시간은 포함하지 않습니다. |
| 모델 호출 결과 | `admissions_ollama_calls_total` | `phase`와 `outcome`별로 모델 호출 실패가 집중되는 단계를 확인합니다. |
| 도구 호출 | `admissions_tool_calls_total` | `tool`과 `outcome`별로 기록된 도구·단계의 호출과 오류를 확인합니다. |
| 모델 VRAM | `admissions_ollama_model_vram_bytes` | 상태 조회 시 Ollama가 보고한 생성 모델 할당량입니다. 0 B는 측정된 할당이 없다는 뜻이며 GPU 이용률은 아닙니다. |

**해석 기준** — [7개 패널의 실제 쿼리](ops/grafana/dashboards/admissions.json)는 백엔드 시작 이후의 누적 카운터와 히스토그램을 사용합니다. 패널 p95는 버킷에서 추정하므로 위 22개 요청의 실측 백분위와 다를 수 있습니다. 전체 응답만 느리다면 Streamlit의 단계별 시간과 도구 히스토그램에서 검색·재랭킹 구간을 확인합니다.

<details>
<summary>PromQL로 지연과 미색인 청크 확인</summary>

[Prometheus](http://localhost:9090)에서 다음 식을 각각 실행합니다. 순서대로 전체 p95(초), 단계별 모델 p95(초), 임베딩 대기 청크 수입니다.

```promql
histogram_quantile(0.95, sum by (le) (admissions_chat_seconds_bucket))

histogram_quantile(0.95, sum by (phase, le) (admissions_ollama_seconds_bucket))

admissions_chunks{state="total"} - ignoring(state) admissions_chunks{state="embedded"}
```

추가 시계열은 `admissions_documents`(학교별 문서), `admissions_crawl_events`(상태별 누적 수집 기록), `admissions_tool_seconds_bucket`(도구 지연), `admissions_container_memory_bytes`와 `admissions_container_cpu_seconds_total`(백엔드 컨테이너 자원)입니다. 수집 오류 수는 DB에 남아 있는 기록이므로 최근 실패 여부는 이벤트 발생 시각도 확인합니다.

</details>

![실제 질문 이후 Grafana의 LLM 지표 7개](presentation/evidence/grafana-llm-7-live.png)

2026-12-18에 “2027학년도 전기 서울대학교 일반대학원 원서접수 기간은 언제인가요?”를 실제 API에 질문한 뒤 캡처했습니다. 답변 1건·출처 3건·도구 단계 4건, Ollama 입력 **755(supervisor)+2,830(answer)** 토큰과 출력 **17+62** 토큰, 단계별 Ollama 호출 각 1건, 도구 호출 4종 각 1건이 기록됐습니다. API 응답은 **71.8초**였고, Grafana의 답변 p95 **78초**는 히스토그램 버킷 보간값입니다. **표본 1건의 p95를 일반적인 지연 성능으로 해석할 수 없습니다.** VRAM `0 B`는 이 실행에서 GPU 할당이 측정되지 않았다는 뜻입니다.

## 코드와 한계

| 경로 | 내용 |
| --- | --- |
| [`backend/`](backend/) | FastAPI, 수집·색인, LangGraph, 검색·프롬프트 |
| [`frontend/`](frontend/) | Streamlit 채팅·운영 화면 |
| [`reranker/`](reranker/) | 로컬 교차 인코더 |
| [`ops/`](ops/) | Prometheus·Grafana 설정 |
| [`evaluation/`](evaluation/) · [`tests/`](tests/) | 회귀셋, RAGAS, 단위 테스트 |

스캔 PDF OCR과 임의 웹 검색은 지원하지 않습니다. [Airflow ETL 분리](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=82-2)는 **미구현 제안**입니다. 깨끗한 볼륨에서의 전체 설치와 Zoom 화면 공유는 별도 리허설이 필요합니다.
