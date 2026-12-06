# StudioFlow Hub - starter (Windows PowerShell 5.1).
# Installs uv if missing, builds the UI if there is no prebuilt one, then starts the Hub
# and opens it in the browser. Safe to run many times; a running Hub is reused.
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$env:Path = "$env:USERPROFILE\.local\bin;$env:APPDATA\npm;$env:Path"

function Say($msg) { Write-Host "  $msg" }

Write-Host ''
Write-Host '  StudioFlow Hub' -ForegroundColor Cyan
Write-Host ''

# 1. uv (Python i pakiety). Python 3.12 uv pobiera sam przy pierwszym starcie.
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Say 'Instaluję uv (jednorazowo)...'
    powershell -NoProfile -ExecutionPolicy Bypass -Command 'irm https://astral.sh/uv/install.ps1 | iex'
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw 'Nie udało się zainstalować uv.' }
}

# 2. Interfejs: gotowy build albo budowanie (wymaga Node.js).
$dist = Join-Path $Root 'apps\desktop\dist\index.html'
if (-not (Test-Path $dist)) {
    if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
        throw 'Brak zbudowanego interfejsu (apps\desktop\dist) i brak Node.js. Zainstaluj Node.js LTS albo skopiuj gotowy folder dist.'
    }
    if (-not (Get-Command pnpm -ErrorAction SilentlyContinue)) {
        Say 'Instaluję pnpm (jednorazowo)...'
        npm install -g pnpm | Out-Null
    }
    Say 'Buduję interfejs (jednorazowo, ok. 1 min)...'
    Push-Location (Join-Path $Root 'apps\desktop')
    try {
        pnpm install --frozen-lockfile
        if ($LASTEXITCODE -ne 0) { throw 'pnpm install nie powiódł się' }
        pnpm run build
        if ($LASTEXITCODE -ne 0) { throw 'Budowanie interfejsu nie powiodło się' }
    } finally { Pop-Location }
}

# 3. Hub. Pierwszy start pobiera FFmpeg, yt-dlp i środowiska wtyczek (kilka minut).
Say 'Uruchamiam Hub. Okno przeglądarki otworzy się samo; nie zamykaj tego okna.'
Say 'Pierwsze uruchomienie pobiera narzędzia i może potrwać kilka minut.'
Push-Location (Join-Path $Root 'core')
try {
    uv run --no-dev python -m studioflow_core @args
} finally { Pop-Location }
