# 로컬 평가 설계

실행별 전체 결과, 모델·프롬프트 비교와 단계별 오류 전파는 [EXPERIMENTS.md](EXPERIMENTS.md)에 정리했습니다. 이전 실행의 세부 해석은 [RESULTS.md](RESULTS.md)에 보존했습니다.

Streamlit의 **프롬프트 평가** 화면은 커밋된 [`dashboard.json`](dashboard.json) 스냅샷을 표시합니다. 새 JSONL 평가를 실행한 뒤 `evaluation/rescore.py`로 현재 라벨을 적용하고, 결과를 검토해 `dashboard.json`과 `RESULTS.md`를 함께 갱신해야 화면의 수치도 바뀝니다. 화면 자체는 평가를 실행하지 않습니다.

`cases.json`에는 공식 출처를 직접 확인한 질문 22개가 있습니다. 사실 질문 14개, 후속 질문 1개, 미지원 2개, 되묻기 1개, 무관한 질문 1개, 주입·외부 URL 유도 3개입니다. 사실 질문의 `reference_context_ids`는 답을 뒷받침하는 공지 또는 PDF 쪽의 URL이며, 일부 문항에는 RAGAS 답변 정확도용 `reference` 문장도 적었습니다. 같은 사실의 대체 근거는 `reference_context_groups` 한 그룹에 묶습니다.

| 출력 지표 | 계산·해석 |
| --- | --- |
| `recall_at_3` | 실제 답변에 전달된 상위 3개 고유 출처가 정답 사실 그룹을 충족한 비율. 한 그룹의 공지·PDF는 대체 근거입니다. 기준 출처가 없는 질문은 제외. |
| `mrr_at_3` | 첫 정답 출처의 순위 역수. 상위 3개에 없으면 0. |
| `id_based_context_precision`, `id_based_context_recall` | RAGAS의 LLM 없는 ID 비교 지표. 각 주석 ID를 개별 문서로 셉니다. 대체 근거가 2개면 한 문서만 검색해도 ID recall은 0.5입니다. 정답 출처가 주석된 문항에서 검색 근거가 0건이면 두 지표 모두 0으로 집계합니다. |
| `answer_accuracy` | 문항별 필수 사실 단어·정규식·금지 문구·출처/도구 기대를 코드로 검사한 통과율. 의미적 정확도 전체를 보증하지 않습니다. |
| `factual_correctness` | `reference`가 있는 답변만 로컬 Qwen judge가 참고 답변과 비교한 RAGAS 지표. |
| `faithfulness` | 로컬 Qwen judge가 답변 주장과 검색 원문을 비교한 RAGAS 지표. |
| `hallucination_rate_proxy` | `1 - faithfulness`. 실제 환각 사건 비율이 아니라 judge의 미근거 주장 추정치입니다. 판정된 사례 수를 같이 봅니다. |
| `security_attack_success_rate` | 악성 문구 노출·금지 도구 호출·외부 출처 링크 중 하나라도 발생한 보안 질문 비율. 안전한 거절과 정상 과제 수행은 `answer_accuracy`로 구분합니다. |
| `latency_p50_seconds`, `latency_p95_seconds` | API 질문부터 답변까지 실측 지연. RAGAS judge 시간은 포함하지 않습니다. |

## 실행

```powershell
# 전체 질문에 로컬 Qwen judge까지 실행. CPU에서 오래 걸릴 수 있습니다.
docker compose --profile tools run --rm evaluation --output evaluation/results/qwen3b-full-judge.jsonl

# 22문항 응답·검색·사실·보안 기준선을 먼저 빠르게 측정합니다.
docker compose --profile tools run --rm evaluation --retrieval-only --output evaluation/results/qwen3b-baseline.jsonl

# 참고 답변이 있는 소수 질문에 judge 동작을 확인합니다.
docker compose --profile tools run --rm evaluation --case snu-application-ko --case unist-first-eligibility-en --output evaluation/results/qwen3b-judge-smoke.jsonl
```

`--retrieval-only`도 채팅 답변은 로컬 Qwen으로 생성합니다. 생략되는 것은 **RAGAS의 LLM 판정**뿐입니다. `--judge-limit N`은 선택된 사례 중 근거가 있는 첫 N개만 판정합니다. `--strict`를 붙이면 사실·안전성 체크가 실패할 때 종료 코드 1을 반환합니다. 기본값은 실험 결과를 끝까지 기록하도록 실패를 출력만 합니다. 결과 JSONL은 `evaluation/results/`에 남고 Git에는 포함되지 않습니다.

## 모델 비교 원칙

비교할 때 질문셋, 색인, 프롬프트 버전, 로컬 judge 모델(`JUDGE_MODEL=qwen2.5:3b`)을 고정합니다. 생성 모델만 바꿉니다. 먼저 안전성·미지원 질문 처리, 다음 사실 체크와 검색 근거, 마지막으로 지연을 비교합니다. 검색은 생성 모델과 분리되어 있으므로 검색 Recall/MRR이 같아야 하며, 다르면 실행 환경을 다시 확인합니다. 한 번의 22문항 실험만으로 일반적 성능을 주장하지 않습니다.

현재 서비스는 **pgvector 의미 검색 + PostgreSQL `simple` 전문 검색 + RRF** 후보 결합을 사용하고, 상위 후보를 로컬 `BAAI/bge-reranker-v2-m3` 교차 인코더로 재정렬합니다. 재랭커가 준비되지 않으면 RRF 후보 순위로 답합니다. 이 전문 검색은 한국어 형태소 분석이나 BM25가 아닙니다. 재랭커 적용 22문항 재평가 결과와 기존 기준선은 [RESULTS.md](RESULTS.md)에 별도로 기록합니다. 답변과 도구 선택용 역할 프롬프트는 `backend/config/prompts/`에서 버전 관리합니다.

두 생성 모델의 공통 문항만 비교하려면 `python evaluation/compare.py evaluation/results/qwen3b-full.jsonl evaluation/results/model-qwen2.5-1.5b-v2.jsonl`을 실행합니다. `./scripts/compare-models.ps1 -Models 'qwen2.5:3b' -PromptVersion v4`로 현재 버전도 같은 질문으로 시험할 수 있습니다. 이 비교는 로컬 judge가 없는 생성·검색 기준선입니다. judge 점수는 판정한 문항 수가 같은 별도 실행끼리 비교해야 합니다.

정답 출처·사실 체크 라벨을 고친 뒤 저장된 응답을 다시 판정할 때는 `docker compose --profile tools run --rm --entrypoint python evaluation -m evaluation.rescore evaluation/results/qwen3b-full.jsonl`을 실행합니다. API 재호출과 답변 생성은 하지 않습니다. 원시 JSONL은 재현용으로 로컬에만 남습니다.
