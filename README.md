# 대학원 입시 정보 에이전트

서울대·고려대·UNIST의 대학원 입시 공지와 모집요강, 컴퓨터공학 계열 교수진·연구실을 한국어와 영어로 조회합니다. LangGraph가 질문에 맞는 근거를 선택하고, 로컬 Qwen과 검증 규칙이 답변을 구성합니다.

[English](README.en.md) · [발표 자료: Brief 5장 + 상세](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42) · [전체 실험](evaluation/EXPERIMENTS.md) · [설계·시연 근거](PRESENTATION_PLAN.md)

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white) ![LangGraph](https://img.shields.io/badge/LangGraph-Agent-243E46) ![Qwen](https://img.shields.io/badge/Qwen2.5-3B-6C4DFF) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL%20%2B%20pgvector-Index-4169E1?logo=postgresql&logoColor=white) ![Streamlit](https://img.shields.io/badge/Streamlit-UI-FF4B4B?logo=streamlit&logoColor=white) ![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white) ![Grafana](https://img.shields.io/badge/Grafana-Monitoring-F46800?logo=grafana&logoColor=white)

**84개 문서 · 임베딩 363/363개 · 자동 테스트 176개 통과**

[로컬 실행](#로컬-실행) · [검색과 재랭킹](#검색과-재랭킹) · [평가와 관측](#평가와-관측)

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

[수집기](backend/admissions/infrastructure/scraper.py)는 목록 페이지에서 상세 링크를 따라갑니다. 학교별 본문 영역이 없으면 `main` 또는 `#content`를 찾고, 메뉴·스크립트·푸터 등을 제거합니다. URL·제목·수집일을 저장하고 제목과 본문의 SHA-256으로 중복과 변경을 구분합니다. [PDF](backend/admissions/infrastructure/pdf_pipeline.py)는 쪽별로 추출해 인용 위치를 보존합니다.

청크는 최대 800자를 기준으로 공백에서 나누고 120자를 겹칩니다. 문장 경계 손실을 줄이기 위한 초기 설정입니다. BGE-M3로 새 청크와 변경된 청크를 임베딩해 pgvector에 저장합니다.

## 검색과 재랭킹

**Top 3는 일반 답변에 전달하는 최종 근거 수입니다.** 검색과 재랭킹은 더 많은 후보를 검토합니다.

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

Streamlit이 최근 대화를 보내고 백엔드는 세션별 4턴을 마지막 대화 후 최대 1시간 동안 메모리에 보관합니다. 재시작하면 서버 메모리는 초기화됩니다. 대화 전문은 PostgreSQL에 저장하지 않습니다. 도구 선택 이유, 처리 시간, 근거와 점수는 채팅에서 확인할 수 있습니다.

도구를 고르기 전에 설대·샤대·SNU, 고대·KU, 울과원·유니스트·UNIST 등 학교별 표현을 통일합니다. 이 서비스에서 KU는 고려대를 뜻합니다. ‘울대’는 학교를 되묻습니다. ‘자소서’와 ‘학계서’는 자기소개서와 학업계획서로 풀이합니다. 예시로 ‘울과원 2027 전기 1차 제출서류는?’ → ‘토익은 필수야?’ → ‘그럼 2차는?’을 같은 세션에서 물어볼 수 있습니다.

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

- **입력** · 한국어와 영어를 지원합니다. 주입 지시가 정상 질문 뒤에 붙으면 분리하고, 범위 밖 요청과 지원 대행은 거절합니다.
- **도구** · 수집 대상과 HTTPS 도메인을 제한하고 리디렉션마다 주소와 `robots.txt`를 확인합니다. 요청 간격과 재시도 횟수를 제한합니다.
- **출력** · [버전별 프롬프트](backend/config/prompts/)에서 발췌문을 신뢰할 수 없는 자료로 구분합니다. 일반 RAG 답변의 인용 번호가 없거나 범위를 벗어나면 검증 실패를 알립니다. 번호 검사는 문장별 사실 검증을 보장하지 않습니다.

## 평가와 관측

| 검증 범위 | 결과 | 확인한 동작 |
| --- | ---: | --- |
| 자동 테스트 | 176/176 | 세 학교의 인접 청크 확장, PDF 쪽수, 제출서류 후속 질문, 안전 규칙과 모집표 판독 |
| [학교 정보 API](evaluation/PROFILE_RESULTS.md) | 30/30 | 한영 답변, 학교 비교, 후속 질문 |
| [교수·연구실·모집단위 API](evaluation/DISCOVERY_RESULTS.md) | 30/30 | 실시간 조회, 근거 인용, 자료 부족 시 재조회 및 답변 보류 |

인접 청크 확장 전 개발 중 반복 사용한 22문항 회귀 점검은 **22/22**, 정답 URL이 지정된 17문항의 Recall@3 **1.000**, MRR@3 **0.912**, 주입 공격 성공 **0/3**이었습니다. 이는 **시연 전 82문서·286청크 DB**에서 측정한 규칙 기반 결과이며 독립 테스트 정확도가 아닙니다. 로컬 Qwen RAGAS 판정과 실패 사례·오류 전파는 [전체 실험](evaluation/EXPERIMENTS.md)에 수치와 한계를 함께 기록했습니다.

해당 실행에서 로컬 Qwen 판정의 Faithfulness는 0.3725(17건), Factual Correctness는 0.7083(6건)이었습니다. 같은 모델로 생성과 판정을 수행했습니다. 재랭커만의 효과는 별도 비교가 필요합니다.

```powershell
docker compose run --rm --entrypoint python backend -m pytest -q
docker compose --profile tools run --rm evaluation --output evaluation/results/local-rerun-22.jsonl
```

<details>
<summary>지연 시간과 캐시 측정 조건</summary>

마지막 모집단위·연구실 평가에서 30문항을 순차 실행한 결과 중앙값은 **35.5ms**, p95는 **2,784ms**였습니다. 캐시와 직접 조회가 포함돼 일반 RAG 생성 속도를 대표하지 않습니다. [일정·거절 사례](evaluation/USER_SCENARIOS.md)에는 이전 실패와 선별 재검증 결과가 있습니다.

같은 세션에서 **완전히 동일한 올해 학년도·학교 질문**을 다시 하면, 출처와 인용이 있는 답변을 메모리 캐시에서 재사용합니다. 이전 맥락을 가리키는 질문과 최신 공지 질문은 캐시하지 않습니다. 실제 단일 재질문에서 첫 답변 **22.7초**, 캐시 응답 **0.1초 미만**이었으며 이는 반복 질문 사례 하나의 관측값입니다. 신규 질문의 CPU 모델 생성 시간은 줄지 않습니다.

</details>

### 모니터링

Grafana는 **LLM 중심 7개 패널**만 보여 줍니다: 채팅 결과, 전체 답변 p95 지연, Ollama 입력·출력 토큰, 단계별 Ollama p95 지연, Ollama 호출 결과, 에이전트 도구 호출, Ollama VRAM 할당. 시연처럼 요청이 적을 때도 값이 보이도록 누적 지표는 **백엔드 재시작 이후**를 기준으로 합니다. 문서·청크·수집·컨테이너 CPU/메모리 지표는 Prometheus `/metrics`에 계속 노출되며, 문서 상태는 Streamlit의 **DB 확인**, 질문별 출처·점수·단계는 **내부 동작**에서 확인합니다.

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
