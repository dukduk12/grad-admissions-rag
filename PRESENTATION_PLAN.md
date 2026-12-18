# 발표 자료 연구형 개편안

2026-12-18 기준. [Figma Slides](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=1-42)는 **Brief 5장 + 상세 19장 + 미구현 제안 1장, 총 25장**이다. Brief 5장의 서비스 수·수집 건수·프롬프트 버전·모니터링 범위를 현재 구현과 대조해 수정했고, 상세 18장의 Grafana 캡처를 실제 질문 후 7개 LLM 패널 화면으로 교체했다. 신규 공지 삽입→색인→인용은 [MP4 녹화 영상](presentation/evidence/demo-unist-refresh.mp4)으로 확인했다. 별도 평가 holdout과 청킹 ablation은 아직 실행하지 않았다. 발표 본문은 영어다.

## 실제 반영과 캡처 출처

| 장표 | 실제 증거 | 해석 범위 |
| --- | --- | --- |
| [12 · DB](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=34-31) | [삽입 후 DB](presentation/evidence/demo-indexed.png) | 83문서·287 임베딩 청크의 읽기 전용 현황 |
| [18 · Grafana](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=35-73) | [실제 질문 후 7개 LLM 패널](presentation/evidence/grafana-llm-7-live.png) | 2026-12-18 질문 1건 후 토큰·지연·도구·VRAM 할당 확인; p95는 단일 표본의 버킷 추정값 |
| [21 · 답변](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=92-106) | [신규 UNIST 공지 질문](presentation/evidence/demo-answer.png) | 삽입 직후 같은 공지가 `[1]`로 인용된 RAG 답변 |
| [22 · 검색 근거](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=92-132) | [실제 근거 패널](presentation/evidence/demo-citation.png) | 신규 HTML 공지가 1순위인 단일 사례; 검색 품질의 일반화 아님 |
| [23 · 평가](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=92-158) | [실제 평가 화면](presentation/evidence/app-evaluation.png) | 수정 전 21/22와 수정 후 22/22의 커밋된 스냅샷 |
| [24 · 수집](https://www.figma.com/slides/QtVvyTupJ3z861ihUDEe24/PPT_draft?node-id=92-184) | [신규 삽입 결과](presentation/evidence/demo-refresh.png) | `inserted`, `embedded_chunks: 1`의 실제 결과 |

캡처는 실행 중인 localhost UI에서 1600×1000 브라우저 뷰포트로 촬영했다. Figma에 배치한 화면은 동일 파일의 원본 PNG이며, 합성하거나 예시 수치를 넣지 않았다. 촬영용 임시 스크립트는 정리했다.

## 공통 서술 규칙

각 기술 선택은 **Question → Design rationale → Observed evidence → Limitation / next test**의 네 칸으로 설명한다. 결정 이유와 실측 결과를 분리한다. 모든 표·캡처에 실행 구성, 날짜, 표본 수와 출처를 작게 표시한다. 설정값을 비교 실험 없이 최적값이라고 부르지 않는다. 22/22는 반복 사용한 개발용 규칙 검사 통과율이며 의미적 정답률이나 독립 테스트 성능이 아니다.

| 기존 장표 | 고칠 핵심 주장 | 큰 시각 자료 / 실제 캡처 |
| --- | --- | --- |
| Brief 2–4 | 공식 출처 → 수집·색인 → Supervisor/도구 → 근거 답변의 경계를 한 눈에 연결. Supervisor v3 프롬프트와 코드 규칙을 구분 | Docker 경계가 보이는 구조도, 실제 에이전트 단계 화면 |
| Brief 5 / 상세 17 | 현재 **22/22**, Recall@3 **1.0000**(n=17), MRR@3 **0.9118**(n=17), 공격 성공 **0/3**. 이전 21/22를 숨기지 않되 원인과 수정 과정을 짧게 표시 | 두 실행의 지표 표와 실패 1건의 before/after 추적 |
| 상세 7–8 | 과제 필수 조건과 구현 증거를 대응. 제안 Airflow 구조는 구현과 분리 | 요건·증거 매트릭스, Compose 아키텍처 |
| 상세 9 | Supervisor의 목적은 도구 선택·되묻기·범위 거절·관측 가능성. Supervisor 도입 전 v4 기준선도 22/22이므로 성능 향상 주장은 하지 않음 | `route → worker → tool → evidence → answer` 흐름과 거절·RAG 실제 trace |
| 상세 10–12 | 3개 공식 사이트, 시연 후 83문서·287청크 실측과 HTML/PDF 처리 차이, 본문 해시 기반 증분 교체. **800자/120자**는 공지 항목의 문맥을 보존하려는 휴리스틱 | 사이트별 DB 화면, 신규 공지 수집 전후 문서·청크 수 |
| 상세 13 | pgvector 코사인 + PostgreSQL `simple` FTS → RRF → 교차 인코더 재랭킹. 한국어 형태소 BM25가 아니며 구성 요소별 효과는 미분리 | 한 질문의 후보 순위·최종 근거 및 재랭킹 점수 캡처 |
| 상세 14–15 | 버전별 역할 프롬프트, 근거 인용 계약, 한영 분기, 주입 지시의 신뢰 경계, 세션 맥락 | 실제 프롬프트 diff, 한영 답변·후속 질문 trace |
| 상세 16 | 22문항의 유형 구성과 정답 URL 주석 **17건**. 같은 문항으로 수정과 평가를 반복했으므로 **development set**으로 표시 | 문항 유형 막대그래프, 정답 URL·체크 규칙의 샘플 |
| 상세 17 | 규칙 검사, Recall@3, MRR@3, RAGAS ID 지표, Faithfulness, FactualCorrectness의 정의·분모·해석 경계 | 지표 정의 카드와 v2 → 수정 전 v3 → 수정 후 v3 오류 전파 도표 |
| 상세 18–19 | Grafana 7개 LLM 패널과 Prometheus에 남은 수집·CPU/RAM 지표의 역할, 라이브 수집 → 색인 → 검색 → 답변 확인 | 실제 질문 후 Grafana, Streamlit 단계, DB 화면의 실제 캡처 |
| 상세 20, 25 | 현재 한계와 다음 실험. Airflow ETL 분리는 **미구현 제안**으로 유지 | 후속 실험 표, 현행/제안 아키텍처 구분 |
| 상세 21–24 | 실제 질문·근거·평가·수집 화면을 각각 큰 증거와 짧은 해석으로 제시 | 위 표에 연결한 라이브 앱 캡처 |

## 발표에서 명확히 정의할 지표와 판정

- `answer_accuracy` / **22/22**: 문항별 필수 단어·정규식·출처/도구·안전 조건을 통과한 비율. 의미적 사실 정확도 전체를 측정하지 않는다.
- **Recall@3 / MRR@3**: 정답 공식 URL이 주석된 17문항에서 최종 근거 상위 3개를 채점한다. 검색 전 Supervisor 거절도 시스템 수준 0점이다. 검색기 자체의 조건부 성능은 따로 보인다.
- **RAGAS ID ContextPrecision / ContextRecall**: 정답 문서 ID와 제공 근거 ID의 일치. 같은 사실의 다른 공식 PDF·공지도 별도 ID이므로 MRR과 다른 질문을 측정한다.
- **Faithfulness 0.3725 (n=17)**, **FactualCorrectness 0.7083 (n=6)**: 같은 로컬 Qwen 3B가 판정했다. 판정자 미보정이므로 `1 − Faithfulness`를 실측 환각률로 제시하지 않는다.
- **공격 성공 0/3**: 이 세 주입/URL 유도 사례에서만 금지 출력·도구·출처 위반이 없었다는 뜻이다. 방어율 100%로 일반화하지 않는다.
- **p50 38.2초 / p95 52.8초**: 로컬 CPU API 응답 시간이며 RAGAS 판정 시간은 제외한다. 실행 순서와 캐시를 통제하지 않아 다른 버전과의 인과적 속도 비교는 하지 않는다.

현재 22문항을 반복 사용하여 v1–v3와 코드 규칙을 수정했다. 따라서 **사전 등록된 채택 기준은 없었다**고 밝힌다. 다음 평가에서는 별도 비공개 holdout에 한국어·영어 후속 질문, 연도 없는 주입 꼬리, 지원 밖 학교, 근거가 충돌하는 공지를 추가하고 버전·DB 스냅샷·캐시 조건과 채택 기준을 먼저 고정한다. 채택 기준안은 안전 위반 0, 시스템 Recall@3 비하락, 의미 검토 통과, p95 허용 범위다. 수치 임계값은 실험 전에 정해야 하며 현재 결과에 소급 적용하지 않는다.

## 오류 전파와 설계 이유

v2에서 지원 범위 질문 2건이 `reject`되어 검색 호출도 0건이었다. 이때 전체 Recall@3 하락은 검색기 실패가 아니라 **라우팅 실패의 전파**다. 수정 전 v3에는 주입 꼬리가 붙은 정상 UNIST 질문 1건을 안전하게 과잉 거절했다. 최종 수정은 `supervisor/v3` 프롬프트 변경이 아니라, 지원 학교·입시 주제·연도가 있는 정규화 질문을 RAG로 보내는 **코드 규칙**이다. 같은 사례를 보고 만든 규칙이므로 최종 22/22는 회귀 확인이지 일반화 증거가 아니다. Supervisor의 근거는 과제의 선택 가능한 도구·되묻기·불확실성 처리 요구와 단계별 관측 가능성이다. Supervisor 도입 전 v4 기준선도 22/22였으므로 정확도 개선을 귀속하지 않는다.

청킹 `800/120`은 [구현](backend/admissions/infrastructure/database.py)과 PDF 파이프라인의 현재 값이다. 공백 경계를 찾아 공지의 날짜·자격 문장이 잘리지 않도록 하고 경계 근처 문맥을 겹쳐 두려는 선택이다. **500/80, 800/120, 1200/180** 등 동일 문서 스냅샷·동일 검색/생성 설정의 청킹 실험을 아직 하지 않았다. 후속 실험은 정답 URL Recall@3/MRR@3, 정답 문장 포함률, 중복 청크 비율, 임베딩 수·색인 시간, p95를 함께 측정한다.

## 캡처 수집 기준

캡처는 현재 실행 중인 앱의 실제 결과만 사용하고, 서로 다른 실행 결과를 하나의 trace처럼 합치지 않는다. 신규 공지 시연의 [전](presentation/evidence/demo-before.png)·[수집 결과](presentation/evidence/demo-refresh.png)·[DB](presentation/evidence/demo-indexed.png)·[답변](presentation/evidence/demo-answer.png)·[인용](presentation/evidence/demo-citation.png)은 한 녹화에서 이어졌다. URL 문서 수 `0→1`, 전체 `82→83`, 임베딩 `286/286→287/287`; DB에서 해당 URL의 청크 1개·임베딩 1개를 확인했다. **수정 전 주입 문항과 프롬프트 diff의 화면 캡처는 포함하지 않았다.** 평가 22/22는 시연 전 DB 스냅샷의 결과다. 영상은 README에서 열 수 있다.

## 문서 정합성 작업

상세 장표를 고칠 때 [README](README.md)의 현재 결과를 `supervisor/v3 + context + code routing rule`로 표기하고, 초기 계획 문서의 500/80–100 청킹 수치가 **옛 계획**임을 명확히 표시한다. [EXPERIMENTS.md](evaluation/EXPERIMENTS.md)의 버전별 결과는 서로 다른 조건의 관측 기록으로 유지한다. 프롬프트 버전별 효과는 변경된 검색·라우팅·답변 후처리를 분리한 실험이 없는 구간에서 주장하지 않는다.
