param([string]$BackendUrl = 'http://localhost:8000')

$admissionYear = (Get-Date).Year
if ((Get-Date).Month -ge 7) { $admissionYear++ }
if ($admissionYear -ne 2027) {
    throw 'The curated FAQ set covers 2027 only. Review official sources before warming another year.'
}

$questions = @(
    '서울대 2027학년도 대학원 전기 원서접수 기간은 언제인가요?',
    'UNIST 2027학년도 전기 1차 대학원 모집요강의 일반 지원 자격은?',
    'UNIST 2027학년도 전기 2차 대학원 원서접수는 언제 시작하고 마감하나요?'
)

foreach ($question in $questions) {
    $body = @{ question = $question; history = @() } | ConvertTo-Json -Compress
    $response = Invoke-RestMethod -Uri "$($BackendUrl.TrimEnd('/'))/chat" -Method Post `
        -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body)) -TimeoutSec 300
    if ($response.worker -ne 'rag' -or -not $response.sources -or $response.answer -notmatch '\[\d+\]') {
        throw "FAQ warmup did not produce a cited RAG answer: $question"
    }
    $repeat = Invoke-RestMethod -Uri "$($BackendUrl.TrimEnd('/'))/chat" -Method Post `
        -ContentType 'application/json; charset=utf-8' -Body ([Text.Encoding]::UTF8.GetBytes($body)) -TimeoutSec 300
    if (-not $repeat.cache_hit) {
        throw "FAQ cache was not used on the repeated request: $question"
    }
    Write-Host "Cached: $question"
}
