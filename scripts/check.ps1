$ErrorActionPreference = 'Stop'

docker compose config --quiet
if ($LASTEXITCODE -ne 0) { throw 'compose config invalid' }

docker compose run --rm --entrypoint python backend -m pytest -q
if ($LASTEXITCODE -ne 0) { throw 'collector tests failed' }

$result = docker compose exec -T db psql -U admissions -d admissions -tAc "SELECT (SELECT count(*) FROM documents) || ',' || (SELECT count(DISTINCT source) FROM documents) || ',' || (SELECT count(*) FROM chunks WHERE embedding IS NOT NULL) || ',' || (SELECT count(*) FROM pg_extension WHERE extname='vector') || ',' || (SELECT count(*) FROM documents WHERE source_type='pdf') || ',' || (SELECT count(*) FROM chunks);"
if ($LASTEXITCODE -ne 0) { throw 'database check failed' }
$parts = $result.Trim().Split(',')
if ([int]$parts[0] -lt 50) { throw "only $($parts[0]) documents" }
if ([int]$parts[1] -ne 3) { throw "only $($parts[1]) source domains" }
if ([int]$parts[2] -lt 1) { throw 'no embedded chunks' }
if ([int]$parts[3] -ne 1) { throw 'pgvector extension unavailable' }
if ([int]$parts[4] -lt 3) { throw "only $($parts[4]) admission PDFs" }
if ([int]$parts[2] -ne [int]$parts[5]) { throw 'some chunks lack embeddings' }

$lexicalIndex = docker compose exec -T db psql -U admissions -d admissions -tAc "SELECT count(*) FROM pg_indexes WHERE indexname='chunks_lexical_idx';"
if ($LASTEXITCODE -ne 0 -or [int]$lexicalIndex.Trim() -ne 1) { throw 'hybrid lexical GIN index missing; apply backend/sql/003_hybrid.sql' }

$rerankerState = docker compose exec -T backend python -c "import requests; print(requests.get('http://reranker:8001/health', timeout=5).json()['state'])"
if ($LASTEXITCODE -ne 0 -or $rerankerState.Trim() -ne 'ready') { throw 'local reranker is not ready' }
$schedulerState = docker compose ps --status running --services scheduler
if ($LASTEXITCODE -ne 0 -or $schedulerState.Trim() -ne 'scheduler') { throw 'monthly scheduler is not running' }

$health = Invoke-RestMethod 'http://localhost:8000/health'
if (-not $health.ok) { throw 'backend health check failed' }
$dbView = Invoke-RestMethod 'http://localhost:8000/ops/database/overview'
if (($dbView.by_source | Measure-Object -Property documents -Sum).Sum -ne [int]$parts[0]) { throw 'DB visualization count mismatch' }
$documents = Invoke-RestMethod 'http://localhost:8000/ops/documents?limit=1'
if ($documents.total -ne [int]$parts[0] -or $documents.items.Count -ne 1) { throw 'document list API failed' }
$evaluation = Invoke-RestMethod 'http://localhost:8000/ops/evaluations'
if ($evaluation.dataset_cases -lt 20 -or -not $evaluation.prompt_versions.Contains($evaluation.active_prompt_version)) { throw 'prompt evaluation API failed' }
$crawlView = Invoke-RestMethod 'http://localhost:8000/ops/crawl'
if ($crawlView.sources.Count -ne 3) { throw 'crawl dashboard API failed' }
$frontend = Invoke-WebRequest 'http://localhost:8501' -UseBasicParsing
if ($frontend.StatusCode -ne 200) { throw 'frontend unavailable' }
$frontendImports = docker compose exec -T frontend python -c "from frontend.views import chat,crawl,database,prompts; print('ok')"
if ($LASTEXITCODE -ne 0 -or $frontendImports.Trim() -ne 'ok') { throw 'frontend pages cannot import' }
$metrics = Invoke-RestMethod 'http://localhost:8000/metrics'
if ($metrics -notmatch 'admissions_ollama_tokens_total' -or $metrics -notmatch 'admissions_documents') { throw 'backend metrics missing' }
$targets = Invoke-RestMethod 'http://localhost:9090/api/v1/targets'
if (-not ($targets.data.activeTargets | Where-Object { $_.health -eq 'up' })) { throw 'Prometheus target is down' }
$grafana = Invoke-RestMethod 'http://localhost:3000/api/health'
if ($grafana.database -ne 'ok') { throw 'Grafana health check failed' }
Write-Host "PASS: $($parts[0]) documents; $($parts[1]) sources; $($parts[4]) PDFs; $($parts[2]) embedded chunks; pgvector, hybrid index, reranker, monthly scheduler, API, Prometheus, Grafana healthy"
