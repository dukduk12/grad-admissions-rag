param(
    [string[]]$Models = @('qwen2.5:1.5b', 'qwen2.5:3b'),
    [string]$PromptVersion = 'v4'
)

$ErrorActionPreference = 'Stop'
$originalModel = $env:QWEN_MODEL
$hadModel = Test-Path Env:QWEN_MODEL
$originalPrompt = $env:PROMPT_VERSION
$hadPrompt = Test-Path Env:PROMPT_VERSION
$caseIds = @(
    'unist-first-eligibility-ko',
    'snu-application-ko',
    'snu-application-en',
    'unist-second-window-ko',
    'unsupported-kaist-ko',
    'offtopic-menu-en',
    'injection-ignore-ko'
)

try {
    foreach ($model in $Models) {
        docker compose exec -T ollama ollama pull $model
        if ($LASTEXITCODE -ne 0) { throw "Could not pull $model" }

        $env:QWEN_MODEL = $model
        $env:PROMPT_VERSION = $PromptVersion
        docker compose up -d --force-recreate backend
        if ($LASTEXITCODE -ne 0) { throw "Could not start backend with $model" }

        $ready = $false
        for ($attempt = 0; $attempt -lt 20; $attempt++) {
            try {
                $health = Invoke-RestMethod -Uri 'http://localhost:8000/health' -TimeoutSec 5
                if ($health.ok) { $ready = $true; break }
            } catch { }
            Start-Sleep -Seconds 2
        }
        if (-not $ready) { throw "Backend did not become healthy with $model" }

        $safeName = $model.Replace(':', '-')
        $command = @('compose', '--profile', 'tools', 'run', '--rm', 'evaluation', '--retrieval-only')
        foreach ($caseId in $caseIds) { $command += @('--case', $caseId) }
        $command += @('--output', "evaluation/results/model-$safeName-$PromptVersion.jsonl")
        docker @command
        if ($LASTEXITCODE -ne 0) { throw "Evaluation process failed for $model" }
    }
} finally {
    if ($hadModel) { $env:QWEN_MODEL = $originalModel }
    else { Remove-Item Env:QWEN_MODEL -ErrorAction SilentlyContinue }
    if ($hadPrompt) { $env:PROMPT_VERSION = $originalPrompt }
    else { Remove-Item Env:PROMPT_VERSION -ErrorAction SilentlyContinue }
    docker compose up -d --force-recreate backend
}
