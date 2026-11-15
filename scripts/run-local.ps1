# Run the app on this computer with every external service mocked.
#   .\scripts\run-local.ps1              -> http://127.0.0.1:8000, signed in as example@test.com
#   .\scripts\run-local.ps1 -Port 8010   -> another port
#   .\scripts\run-local.ps1 -Empty       -> start without the sample CV and applications
#   .\scripts\run-local.ps1 -Rules       -> rule-based AI instead of the OpenAI mock
param(
    [int]$Port = 8000,
    [switch]$Empty,
    [switch]$Rules
)
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating .venv ..."
    if (Get-Command py -ErrorAction SilentlyContinue) { py -3.12 -m venv .venv } else { python -m venv .venv }
}
$python = ".venv\Scripts\python.exe"
& $python -c "import advisory, uvicorn" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Installing dependencies ..."
    & $python -m pip install --quiet --upgrade pip
    & $python -m pip install --quiet -e ".[dev]"
}

# Local mode: nothing leaves this computer.
$env:ADVISORY_ENVIRONMENT = "local"
$env:ADVISORY_AUTH_MODE = "development"          # signed in as the test account, no Google sign-in
$env:ADVISORY_TEST_ACCOUNT_EMAIL = "example@test.com"
$env:ADVISORY_ADMIN_EMAILS = "example@test.com"
$env:ADVISORY_REPOSITORY_BACKEND = "memory"      # in-memory instead of Firestore + Cloud Storage
$env:ADVISORY_AI_PROVIDER = $(if ($Rules) { "rules" } else { "mock" })  # offline OpenAI mock
$env:ADVISORY_JOB_FETCHER = "mock"               # job links are not downloaded
$env:ADVISORY_SEED_DEMO_DATA = $(if ($Empty) { "false" } else { "true" })
Remove-Item Env:OPENAI_API_KEY, Env:ADVISORY_OPENAI_API_KEY -ErrorAction SilentlyContinue

Write-Host ""
Write-Host "AI CV Advisory Board (local, all services mocked)"
Write-Host "  Open      http://127.0.0.1:$Port/dashboard"
Write-Host "  Account   example@test.com (admin)"
Write-Host "  AI        $env:ADVISORY_AI_PROVIDER   Job links: mock   Data: in memory (reset on restart)"
Write-Host ""
& $python -m uvicorn advisory.web:app --reload --app-dir src --host 127.0.0.1 --port $Port
