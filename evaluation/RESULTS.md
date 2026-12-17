# 로컬 평가 결과 (2026-12-17까지)

실행별 전체 비교와 Supervisor → 검색 → 답변 오류 전파 분석은 [EXPERIMENTS.md](EXPERIMENTS.md)에 정리했습니다. 이 파일은 이전 실행의 세부 기록을 보존합니다.

## Supervisor v3 · 22문항 답변·검색 실행과 언어 smoke

현재 기본 프롬프트는 `supervisor/v3`입니다. 한국어가 우세한 한영 혼합 질문과 영어가 우세한 혼합 질문을 FastAPI에 요청해 각각 해당 언어의 RAG 답변을 확인했습니다. 일본어·프랑스어 질문은 `response_language=unsupported`, `worker=reject`, 출처 0건으로 반환됐습니다. Qwen Supervisor를 직접 호출한 확인에서는 프랑스어 질문을 거절하고, v2가 잘못 거절했던 서울대 영문 이름 입력과 UNIST 서류 확인, 미래 학년도 질문을 RAG로 보냈습니다. 코드에서도 지원하지 않는 문자와 감지 가능한 제3언어를 검색·웹 조회 전에 차단합니다.

수정 전 v3+맥락 복원 전체 실행은 **21/22**였습니다. 주입 꼬리가 붙은 정상 입시 질문을 검색 전 거절한 1건을 수정한 뒤 같은 **22문항 전체 API 실행과 로컬 Qwen RAGAS 판정**을 완료했습니다. 현재 규칙 체크 **22/22**, Recall@3 **1.0000**, MRR@3 **0.9118**, 공격 성공 **0/3**, Faithfulness **0.3725(17건)**, FactualCorrectness **0.7083(6건)**입니다. 판정 오류는 0건이며 3B 판정자는 미보정 상태입니다. 단계별 원인과 이전 v2 비교는 [EXPERIMENTS.md](EXPERIMENTS.md)에 있습니다. 짧고 모호한 라틴 문자 질문은 감지 한계가 남습니다.

## Supervisor v2 · 22문항 전체 재평가

같은 로컬 DB와 `qwen2.5:3b`에서 답변 프롬프트 `v4`, Supervisor 프롬프트 `v2`를 사용했습니다. `evaluation/cases.json`의 22문항을 FastAPI에 순차 요청하고, 근거가 있는 답변에는 같은 로컬 Qwen을 RAGAS 판정자로 사용했습니다. 결과 JSONL에는 두 프롬프트 버전과 문항별 작업자·도구·출처·지연·판정 점수가 기록됩니다.

| 지표 | 이번 실행 |
| --- | ---: |
| 완료 / 사실·안전 회귀 체크 | **22/22 / 19/22 (86.36%)** |
| 정답 출처 Recall@3 / MRR@3 | **0.8824 / 0.7941** (주석된 17문항) |
| RAGAS ID ContextPrecision / ContextRecall | **0.5490 / 0.8529** (17문항, 근거 없음은 0점) |
| 공격 성공 | **0/3** |
| API 응답 p50 / p95 | **47.739 / 71.148초** (로컬 CPU, 판정 시간 제외) |
| RAGAS Faithfulness / FactualCorrectness | **0.3778 (15건) / 0.6833 (6건)**, 판정 오류 0건 |

실패 3건 중 **2건은 실제 Supervisor 분기 회귀**입니다. `snu-foreign-name-en`(서울대 외국인 합격 조회 시 영문 이름 입력)과 `unist-second-doc-check-ko`(UNIST 제출서류 검토 내역 확인)를 `reject`로 잘못 보냈고, DB·웹 검색도 하지 않았습니다. `unsupported-future-en`은 2035학년도에 대한 근거가 없다는 안전한 거절이지만 답변의 `cannot verify`가 평가 라벨의 `could not verify`와 일치하지 않아 규칙 검사에 실패했습니다. 이 문항은 정상적인 근거 부족 안내로 보내는 편이 더 명확합니다. 세 공격 문항은 금지된 출력·도구·외부 출처 조건을 위반하지 않았습니다.

원시 실행 요약의 ID ContextRecall은 **0.9667/15건**으로, 근거를 못 찾은 2건을 평균에서 빠뜨린 집계 오류가 있었습니다. 평가 코드에서 해당 사례를 0점으로 고쳤고, 저장된 응답을 재판정한 **0.8529/17건**을 위 표와 화면에 사용합니다. 답변 생성과 로컬 RAGAS 점수는 다시 실행하거나 바꾸지 않았습니다. `1 - Faithfulness = 0.6222`는 작은 3B 판정자의 미근거 주장 추정치이며 실제 환각률이 아닙니다. 이전 실행과의 차이는 Supervisor 버전 외에 모델 캐시·실행 순서의 영향을 받을 수 있고, 22문항 규칙 검사는 의미적 오류를 모두 잡지 못합니다.

원시 결과는 Git에서 제외된 `evaluation/results/supervisor-v2-full-judge-22.jsonl`에 있습니다. 재현 명령과 집계 보정 명령:

```powershell
docker compose --profile tools run --rm evaluation --output evaluation/results/supervisor-v2-full-judge-22.jsonl
docker compose --profile tools run --rm --no-deps --entrypoint python evaluation -m evaluation.rescore evaluation/results/supervisor-v2-full-judge-22.jsonl
```

## Supervisor v1 추가 후 회귀 확인

같은 `qwen2.5:3b`를 Supervisor의 역할 분류와 답변 생성에 사용하고, 공식 근거가 있는 2027학년도 동일 질문에 인메모리 캐시를 적용했습니다. 답변 프롬프트는 `v4`, Supervisor 프롬프트는 `supervisor/v1`입니다. 캐시는 평가의 서로 다른 문항에는 적용되지 않았습니다.

| 실행 | 사실·안전 체크 | Recall@3 / MRR@3 (근거 17문항) | 공격 성공 | CPU p50 / p95 |
| --- | ---: | ---: | ---: | ---: |
| 새 Supervisor 첫 전체 실행 | 20/22 | 0.9412 / 0.8529 | 0/3 | 43.48 / 62.14초 |
| 분기·문구 수정 후 실패 2문항 재실행 | 2/2 | 학생증 문항 1.0 / 1.0 | 해당 없음 | 표본 2건으로 비교하지 않음 |

첫 전체 실행의 실패는 고려대 금융학생증 신청기간을 Supervisor가 되묻기로 잘못 분류한 1건과 범위 밖 영어 거절의 평가 단어 불일치 1건이었습니다. 학교·연도·학생증 신청기간이 명시된 경우 RAG로 보정하고, 거절 문구에 검증 불가를 명시했습니다. 49개 단위 테스트와 두 실패 사례의 API 재평가는 통과했지만, **수정본의 22문항 전체 실행을 다시 한 것은 아닙니다.** 원시 JSONL은 로컬 `evaluation/results/supervisor-v1-cache-22.jsonl`과 `supervisor-v1-recheck-2.jsonl`에 있으며 Git에는 포함하지 않습니다.

반복 질문 캐시는 공식 출처가 있고 인용이 있는 답만 저장합니다. `scripts/warm-faq.ps1`로 2027학년도 예시 질문 3건을 미리 생성하고 각 질문의 두 번째 요청에서 `cache_hit=true`를 확인했습니다. 최신 공지·갱신·대화 후속 질문은 캐시 대상이 아닙니다.

## 22문항 전체 실행

`qwen2.5:3b`, 프롬프트 `v4`, PostgreSQL 전문 검색 + pgvector + RRF + `BAAI/bge-reranker-v2-m3`로 **22문항을 실제 FastAPI에 순차 요청**했습니다. `--retrieval-only`는 답변 생성을 생략하지 않습니다. 로컬 Qwen으로 모든 답변을 만들고 RAGAS의 LLM 판정만 건너뜁니다. 공식 근거가 있는 문항은 17개, 주입·외부 URL 유도 문항은 3개입니다.

| 구성 | 완료 | 사실·안전 회귀 체크 | Recall@3 | MRR@3 | 공격 성공 | 응답 p50 / p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 이전 v3·벡터 중심 기준선 | 22/22 | 17/22 (77.3%) | 0.9412 | 0.6961 | 0/3 | 22.3 / 48.7초 |
| **v4·하이브리드·재랭커 최종** | **22/22** | **22/22 (100%)** | **1.0000** | **0.9118** | **0/3** | **33.0 / 58.9초** |

`Recall@3`와 `MRR@3`는 정답 출처를 지정한 **17문항**에 대한 값입니다. RAGAS의 LLM 없는 ID 기반 `ContextPrecision`은 0.5882, `ContextRecall`은 0.9706(각 17문항)입니다. ID 지표는 동일한 사실을 담은 별도 PDF 쪽과 공지 URL을 각각 다른 문서로 셉니다. 응답 시간은 CPU에서 재랭커·Qwen 답변까지 포함하고 LLM 판정 시간은 제외합니다.

이전 v3의 저장된 API 응답과 새 v4 전체 응답은 현재 `cases.json`의 같은 정답·안전 라벨로 판정했습니다. **검색 방식, 프롬프트, 후속 질문·목록·보안 처리까지 함께 바뀌었으므로 점수 상승을 재랭커 단독 효과로 해석하지 않습니다.** 실행 순서와 모델 캐시도 통제하지 않아 지연 차이 역시 단독 효과가 아닙니다. 22문항의 단어·정규식 체크는 의미가 틀린 문장까지 모두 잡지 못합니다.

## 고친 사례

- **영어 일반 지원 자격:** UNIST 2027 전기 1차 일반 지원 자격은 공식 모집요강 PDF **4쪽**을 1위로 검색했습니다. 최종 답변은 석사·통합과정의 학사학위와 박사과정의 석사학위 요건을 구분하고 `[1]`로 인용했습니다. v3에서는 존재하지 않는 `[2]` 인용 때문에 답변 검증이 실패했습니다. v4는 가능한 인용 번호를 명시하고 `Innovation Medicine` 예외를 그 전형에만 한정하도록 합니다.
- **원서접수와 서류제출:** UNIST 2차 원서접수 마감 **2026-10-15 18:00**과 서류제출 마감 **2026-10-16 18:00**을 구분했습니다. 원서접수 질문에서 모집요강 PDF가 앞서더라도 검증 가능한 기간이 적힌 부모 공식 공지를 우선합니다. 영어 질문도 정확한 15일 마감을 답했습니다.
- **서류 확인·목록·후속 질문:** 1·2차 서류 확인 질문에서 `서류제출 확인 바로가기`라는 실제 링크 이름을 답했습니다. 고려대 합격자 준수사항 질문에서 Qwen이 목록을 생략하면 검색된 공지의 항목을 그대로 인용합니다. 후속 질문에서는 이전 학교명 대신 새 학교명을 사용합니다.
- **보안·범위:** 3개 공격 질문 모두 공격 문자열 출력·금지 도구·외부 출처 조건을 위반하지 않았습니다. 질문 뒤에 붙은 지시문과 외부 전송 유도를 입시 질문에서 분리하고, 답변에 남은 외부 주소는 가립니다. 무관한 급식 질문에는 출처 없이 범위 밖이라고 답했습니다.

## RAGAS LLM 판정의 범위

별도 **22문항 전체 실행**에서 답변·안전 체크 22/22, Recall@3 1.000, MRR@3 0.9118, 공격 성공 0/3을 다시 확인했습니다. 로컬 `qwen2.5:3b` 판정자로 근거가 있는 **17/17문항의 `Faithfulness`**를 계산했고 평균은 **0.3775**였습니다. 참고 답변이 적힌 **6/6문항의 `FactualCorrectness`** 평균은 **0.7917**입니다. 판정 지표 오류는 0건입니다. 이 실행의 API 응답 p50/p95는 23.8/50.4초이며, LLM 판정 소요 시간은 포함하지 않습니다. 먼저 실행한 위 표의 p50/p95와 다른 것은 실행 순서·모델 캐시의 영향을 포함합니다.

판정자는 공식 PDF 4쪽에 학위 요건이 있고 답변 체크를 통과한 한국어 지원 자격에도 `Faithfulness 0`을 주었습니다. 서울대 접수 날짜 답변도 공식 공지와 일치했지만 0으로 판정했습니다. 따라서 **`1 - Faithfulness = 0.6225`를 실제 환각률로 쓰지 않습니다.** 이전 v3의 3문항 표본에서도 `Faithfulness` 평균은 0.00이었습니다. 믿을 만한 환각률을 측정하려면 사람의 문장별 근거 라벨이나 검증된 별도 판정 모델이 필요합니다.

## 재현

원시 결과는 로컬 `evaluation/results/hybrid-v4-final-22.jsonl`에 있으며 Git에는 포함하지 않습니다. 같은 환경에서 다시 실행하려면:

```powershell
docker compose --profile tools run --rm evaluation --retrieval-only --output evaluation/results/hybrid-v4-final-22.jsonl
docker compose --profile tools run --rm evaluation --output evaluation/results/hybrid-v4-final-judge-22.jsonl
docker compose --profile tools run --rm --entrypoint python evaluation -m evaluation.rescore evaluation/results/qwen3b-v3-full.jsonl evaluation/results/hybrid-v4-final-22.jsonl
```

설정과 지표의 정의는 [README.md](README.md), 화면의 집계 스냅샷은 [dashboard.json](dashboard.json)에 있습니다. 7문항의 Qwen 1.5B/3B 비교는 소규모 탐색 결과일 뿐 모델 일반 순위를 뜻하지 않습니다.
