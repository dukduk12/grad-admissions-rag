# Graduate Admissions Agent

서울대학교·고려대학교·UNIST의 공식 대학원 입학 공지와 모집요강을 검색해 답하는 **로컬 RAG 에이전트**입니다. 답변 생성은 Ollama의 `qwen2.5:3b`, 임베딩은 `bge-m3`, 저장소는 PostgreSQL 17 + pgvector를 사용합니다. 답변 경로에 유료 클라우드 LLM API는 없습니다.

**발표 자료:** [Figma Slides](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42)의 앞 5장은 면접용 Brief, 뒤 15장은 구현·평가 근거를 담은 상세 자료입니다. Brief의 하단 링크를 누르면 관련 상세 장표로 이동합니다. 19번의 시연 순서도는 발표 모드에서 GIF가 재생되지 않아 정적 화면으로 보이며, 신규 공지 삽입은 아래 명령과 UI로 라이브 시연해야 합니다.

## 빠른 실행

Docker Desktop이 실행 중이어야 합니다. 첫 실행에서는 모델 다운로드와 초기 수집이 필요합니다. 저장소 루트의 PowerShell에서 실행하세요.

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

기존 볼륨에 모델과 문서가 있으면 다운로드·초기 수집 명령은 생략할 수 있습니다. 새 데이터베이스에서는 SQL 파일이 초기화 시 적용되며, 위 `003_hybrid.sql` 명령은 기존 볼륨을 위한 재적용 단계입니다. 재랭커는 첫 기동 때 별도 모델을 내려받아 `reranker_models` 볼륨에 보관합니다. `docker compose down`은 데이터를 보존하지만 `down -v`는 DB·모델 볼륨을 삭제합니다.

| 서비스 | 주소 |
| --- | --- |
| Streamlit 채팅·크롤링·DB·프롬프트 평가 | http://localhost:8501 |
| FastAPI 문서 | http://localhost:8000/docs |
| Grafana | http://localhost:3000 |
| Prometheus | http://localhost:9090 |

Grafana 로그인은 `admin`과 `.env`의 `GRAFANA_ADMIN_PASSWORD`입니다. `.env.example`은 로컬 개발용 기본값을 포함하며, 복사한 `.env`는 Git에서 제외됩니다. Streamlit에는 로그인 기능이 없습니다.

## 기술 구성

```mermaid
flowchart LR
  UI[Streamlit] --> API[FastAPI]
  API --> SUP[LangGraph Supervisor]
  SUP --> RAG[RAG agent]
  SUP --> WEB[Official web agent]
  RAG --> DB[(PostgreSQL + pgvector)]
  RAG --> RERANK[BGE reranker]
  SUP --> OLLAMA[Ollama: Qwen2.5 3B / BGE-M3]
  WEB --> CRAWL[Approved HTML + PDF collectors]
  SCHED[Monthly scheduler] --> CRAWL
  PROM[Prometheus] -->|scrape /metrics| API
  PROM --> GRAF[Grafana]
```

| 구성요소 | 역할 |
| --- | --- |
| `backend/` | FastAPI, LangGraph, 수집·PDF 파이프라인, DB 접근, 계측 |
| `frontend/` | FastAPI만 호출하는 Streamlit UI |
| `reranker/` | 로컬 `BAAI/bge-reranker-v2-m3` 교차 인코더 서비스 |
| `evaluation/` | 22문항 회귀셋, RAGAS 실행기, 결과 문서 |
| `ops/` | Prometheus와 Grafana 설정 |
| `scripts/`, `tests/` | 환경 점검과 테스트 |

백엔드는 `domain`(모델·포트), `application`(LangGraph 흐름), `infrastructure`(DB·Ollama·수집·계측), `interfaces`(API·CLI)로 나뉩니다. 프론트에는 크롤러나 DB 직접 접근 코드가 없습니다.

## 수집과 색인

| 공식 출처 | 도메인 | 현재 로컬 볼륨의 문서 |
| --- | --- | ---: |
| 서울대학교 대학원 입학 | `admission.snu.ac.kr` | 21 |
| 고려대학교 대학원 | `graduate.korea.ac.kr` | 40 |
| UNIST 대학원 입학 | `adm-g.unist.ac.kr` | 21 |

현재 로컬 볼륨에서 **79 HTML + 3 PDF = 82문서, 임베딩 완료 청크 286개**를 확인했습니다. 새 복제본에서는 초기 수집을 실행해야 같은 종류의 데이터가 생기며, 원본 사이트 변경에 따라 수치는 달라질 수 있습니다.

HTML 수집기는 목록 링크·페이지네이션을 따라가고 기사 본문을 정제합니다. HTTPS, 허용 도메인·경로, 리다이렉트 목적지, `robots.txt`, 요청 간격(기본 2.5초)을 검사합니다. URL·본문 해시로 중복을 처리하고 429/5xx 및 연결 오류를 재시도합니다. URL·제목·수집 시각을 저장하며 변경된 문서의 청크만 다시 임베딩합니다. 로그인·유료·개인 자료는 수집 대상이 아닙니다. 공개 배포 전 세 사이트의 이용조건은 최종 확인이 필요합니다.

PDF는 `backend/config/pdf_manifest.yaml`에 승인한 서울대 2027 전기, UNIST 2027 전기 1·2차 모집요강만 별도 처리합니다. 20MB·60쪽 상한과 텍스트 품질 검사를 적용하고 쪽수·전형을 보존합니다. 스캔 PDF는 OCR하지 않으며 텍스트가 부족하면 거절합니다.

```powershell
docker compose --profile tools run --rm crawler stats
docker compose --profile tools run --rm crawler crawl --source all --pages 7
docker compose --profile tools run --rm crawler embed
docker compose --profile tools run --rm pdf_ingest list
docker compose --profile tools run --rm pdf_ingest ingest --round unist-2027-spring-2
```

## 질문 처리

1. 명확한 질문은 규칙으로 바로 분기합니다. 모호한 질문에는 로컬 Qwen 도구 호출을 사용하고, 실패 시 안전한 KB 검색으로 돌아갑니다.
2. `search_kb`는 pgvector 코사인 후보와 PostgreSQL `simple` 전문 검색 후보를 RRF로 합친 뒤 로컬 BGE 교차 인코더로 재정렬합니다. 재랭커가 준비되지 않으면 RRF 순위를 사용합니다. 이 전문 검색은 BM25나 한국어 형태소 분석이 아닙니다.
3. Qwen은 번호가 붙은 공식 근거만 받아 답하고, Streamlit은 공식 URL·PDF 쪽수·발췌문·검색 점수·도구 선택 이유·토큰 사용량을 표시합니다. 근거가 부족하면 확인되지 않았다고 답합니다.

| 에이전트 도구 | 동작 |
| --- | --- |
| `search_kb` | 저장된 문서에서 검색·재랭킹 |
| `search_official_web` | 승인 사이트의 최근 공지를 요청 시 읽기 전용 조회 |
| `refresh_official_page` | 명시적으로 승인된 공식 URL 한 건을 재수집·증분 임베딩 |
| `get_system_status` | 모델·색인·재랭커 상태 읽기 |

`search_official_web`은 DB를 수정하지 않으며 범용 웹 검색이 아닙니다. `refresh_official_page`는 명시적 갱신 요청과 승인 URL이 필요합니다. 답변 언어는 프롬프트의 언어가 아니라 사용자 질문의 한국어·영어 단어 수로 선택하므로 혼합 언어 판별은 휴리스틱입니다. 이전 **사용자** 질문만 세션 맥락으로 전달하고 클라이언트가 제공한 과거 assistant 메시지는 무시합니다.

역할 프롬프트와 도구 설명은 `backend/config/prompts/v1`–`v4`에 버전별로 보관합니다. 기본값은 `.env.example`의 `PROMPT_VERSION=v4`입니다. 변경 시 기존 버전을 덮어쓰지 말고 새 버전을 추가해 `backend`를 재기동한 뒤 평가를 다시 실행하세요. 수집 본문은 신뢰하지 않는 자료로 구획하고, 인용 번호는 제공된 번호에 대해 검증합니다.

## 증분 갱신 확인

아래 UNIST 공식 공지는 신규 수집 시연을 위해 초기 배치에서 제외되어 있습니다. **처음 `refresh_official_page`를 실행할 때만 `inserted`가 나옵니다.**

```powershell
$demoUrl = 'https://adm-g.unist.ac.kr/admg/community/notice.do?mode=view&articleNo=308605'
docker compose exec -T db psql -U admissions -d admissions -tAc "SELECT count(*) FROM documents WHERE url='$demoUrl';"
```

첫 결과가 `0`인지 확인한 뒤 Streamlit 채팅에 `이 URL을 새로고침해줘: <위 URL>`을 입력합니다. 내부 동작의 `refresh_official_page` 결과에서 `inserted`와 `embedded_chunks > 0`을 확인하고 다음 쿼리로 청크·임베딩 수를 비교할 수 있습니다.

```powershell
docker compose exec -T db psql -U admissions -d admissions -c "SELECT d.title, count(c.id) AS chunks, count(c.embedding) AS embedded FROM documents d LEFT JOIN chunks c ON c.document_id=d.id WHERE d.url='$demoUrl' GROUP BY d.title;"
docker compose --profile tools run --rm crawler search 'UNIST 2027 전기 1차 수강신청 미완료 등록금 미납 등록후포기 자동' --limit 10
```

## 평가와 관측

```powershell
./scripts/check.ps1
docker compose run --rm --entrypoint python backend -m pytest -q
docker compose --profile tools run --rm evaluation --retrieval-only --output evaluation/results/hybrid-v4-final-22.jsonl
docker compose --profile tools run --rm evaluation --output evaluation/results/hybrid-v4-final-judge-22.jsonl
```

최종 로컬 실행의 22문항에서 키워드·정규식·안전 회귀 체크 **22/22**, 정답 출처가 있는 17문항의 **Recall@3 1.000, MRR@3 0.9118**, 공격 성공 **0/3**, CPU 응답 **p50/p95 33.0/58.9초**였습니다. 이전 v3 실행과는 검색·프롬프트·답변 후처리가 함께 달라 단일 구성요소의 효과로 해석하지 않습니다. 로컬 3B RAGAS 판정자의 Faithfulness 평균 **0.3775(n=17)**는 실제 환각률이 아닙니다. 지표 정의·실행 옵션·원시 사례 해석은 [평가 문서](evaluation/README.md)와 [결과](evaluation/RESULTS.md)에 있습니다.

Streamlit의 내부 동작 화면과 PostgreSQL 이벤트는 요청 단위의 근거·도구 선택을 보여 줍니다. `/metrics` → Prometheus → Grafana는 Qwen 입력·출력 토큰, 호출·도구 지연, 크롤링 결과, 문서·청크 수, 백엔드 컨테이너 CPU·메모리를 집계합니다. 현재 측정 장비(Core Ultra 9 185H, 약 32GB RAM)에서는 Qwen이 CPU로 실행됐으며 GPU 사용률을 추정해 표시하지 않습니다.

`scheduler`는 매월 1일 03:00 KST에 HTML·PDF를 재수집합니다. Docker가 꺼져 있던 동안의 실행은 소급하지 않으며, 수동 단일 URL 갱신과 별개입니다.

## 요구사항과 남은 한계

원문 과제의 필수·선택 항목별 대응은 위 [발표 자료](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42)의 Brief와 상세 장표에서 확인할 수 있습니다. 현재 검색에는 보정된 관련성 임계값이 없고, OCR·복잡한 PDF 표 처리는 지원하지 않습니다. 깨끗한 볼륨에서의 전체 재설치와 실제 Zoom 화면 공유 리허설, 시연용 신규 공지의 현장 삽입은 아직 완료 증거가 없습니다.
