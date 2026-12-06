# StudioFlow Hub - Etap 0 - wspolne funkcje (dot-source z innych skryptow).
# Kompatybilne z Windows PowerShell 5.1.

$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'   # pasek postepu w PS 5.1 drastycznie spowalnia pobieranie
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch {}
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'

$script:Root     = Split-Path -Parent $PSScriptRoot          # ...\etap0
$script:WorkDir  = Join-Path $script:Root '_robocze'          # narzedzia, media, cache (NIE trafia do ZIP)
$script:ToolsDir = Join-Path $script:WorkDir 'narzedzia'
$script:MediaDir = Join-Path $script:WorkDir 'media'
$script:Tool     = @{}                                         # nazwa -> pelna sciezka exe
$script:ErrorLog = $null

New-Item -ItemType Directory -Force -Path $script:WorkDir, $script:ToolsDir, $script:MediaDir | Out-Null

# Pliki pobrane z internetu maja znacznik "Mark of the Web" - zdejmujemy go z naszych skryptow.
Get-ChildItem -Path $script:Root -Recurse -File -Include *.ps1, *.py, *.bat -ErrorAction SilentlyContinue |
    Unblock-File -ErrorAction SilentlyContinue

# ---------------------------------------------------------------- wypisywanie

function Write-Header([string]$Text) {
    Write-Host ''
    Write-Host ('=' * 78) -ForegroundColor DarkCyan
    Write-Host "  $Text" -ForegroundColor Cyan
    Write-Host ('=' * 78) -ForegroundColor DarkCyan
}
function Write-Info([string]$Text) { Write-Host "  $Text" -ForegroundColor Gray }
function Write-Ok([string]$Text)   { Write-Host "  [OK] $Text" -ForegroundColor Green }
function Write-Warn2([string]$Text) { Write-Host "  [!] $Text" -ForegroundColor Yellow }
function Write-Bad([string]$Text)  { Write-Host "  [X] $Text" -ForegroundColor Red }

function Add-ErrorLog([string]$Step, $Err) {
    $line = "[{0}] {1}: {2}" -f (Get-Date -Format 's'), $Step, ($Err | Out-String).Trim()
    if ($script:ErrorLog) { Add-Content -Path $script:ErrorLog -Value $line -Encoding UTF8 }
    Write-Bad "$Step - blad (szczegoly w bledy.log), test idzie dalej."
}

# ---------------------------------------------------------------- pytania

function Read-YesNo([string]$Question, [bool]$Default = $true) {
    if ($script:AutoYes) { Write-Info "$Question -> T (auto)"; return $true }
    $hint = if ($Default) { '[T/n]' } else { '[t/N]' }
    while ($true) {
        $a = Read-Host "  $Question $hint"
        if ([string]::IsNullOrWhiteSpace($a)) { return $Default }
        switch -Regex ($a.Trim().ToLower()) {
            '^(t|tak|y|yes)$' { return $true }
            '^(n|nie|no)$'    { return $false }
        }
        Write-Warn2 'Wpisz T (tak) albo N (nie).'
    }
}

function Wait-Enter([string]$Text = 'Nacisnij Enter, aby kontynuowac') { [void](Read-Host "  $Text") }

function Select-FileDialog([string]$Title, [string]$Filter = 'Pliki wideo/audio|*.mp4;*.mov;*.mxf;*.mts;*.m4a;*.wav;*.mp3;*.mkv|Wszystkie pliki|*.*') {
    try {
        Add-Type -AssemblyName System.Windows.Forms
        $owner = New-Object System.Windows.Forms.Form
        $owner.TopMost = $true
        $dlg = New-Object System.Windows.Forms.OpenFileDialog
        $dlg.Title = $Title
        $dlg.Filter = $Filter
        $dlg.Multiselect = $false
        $res = $dlg.ShowDialog($owner)
        $owner.Dispose()
        if ($res -eq [System.Windows.Forms.DialogResult]::OK) { return $dlg.FileName }
    } catch { Add-ErrorLog 'okno wyboru pliku' $_ }
    return $null
}

# ---------------------------------------------------------------- JSON / pliki

function Save-Json($Object, [string]$Path) {
    $json = $Object | ConvertTo-Json -Depth 10
    [IO.File]::WriteAllText($Path, $json, (New-Object Text.UTF8Encoding $false))
}

function Save-Text([string]$Text, [string]$Path) {
    [IO.File]::WriteAllText($Path, $Text, (New-Object Text.UTF8Encoding $false))
}

# ---------------------------------------------------------------- procesy

# Windows: poprawne cytowanie argumentow (PS 5.1 / .NET Framework nie ma ArgumentList).
function ConvertTo-ArgString([string[]]$ArgList) {
    $parts = foreach ($a in $ArgList) {
        if ($null -eq $a) { continue }
        if ($a -eq '') { '""'; continue }
        if ($a -notmatch '[\s"]') { $a; continue }
        $escaped = $a -replace '(\\*)"', '$1$1\"'
        $escaped = $escaped -replace '(\\+)$', '$1$1'
        '"' + $escaped + '"'
    }
    return ($parts -join ' ')
}

# Uruchamia program, zbiera stdout/stderr, mierzy czas, pilnuje timeoutu.
function Invoke-Native([string]$Exe, [string[]]$ArgList, [int]$TimeoutSec = 600) {
    $psi = New-Object Diagnostics.ProcessStartInfo
    $psi.FileName = $Exe
    $psi.Arguments = ConvertTo-ArgString $ArgList
    $psi.UseShellExecute = $false
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $psi.CreateNoWindow = $true
    try {
        $psi.StandardOutputEncoding = [Text.Encoding]::UTF8
        $psi.StandardErrorEncoding = [Text.Encoding]::UTF8
    } catch {}
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $p = New-Object Diagnostics.Process
    $p.StartInfo = $psi
    try { [void]$p.Start() } catch {
        return [pscustomobject]@{ ExitCode = -1; Seconds = 0; StdOut = ''; StdErr = "Nie mozna uruchomic: $Exe - $($_.Exception.Message)"; TimedOut = $false }
    }
    $outTask = $p.StandardOutput.ReadToEndAsync()
    $errTask = $p.StandardError.ReadToEndAsync()
    $finished = $p.WaitForExit($TimeoutSec * 1000)
    if (-not $finished) { try { $p.Kill() } catch {} ; $p.WaitForExit(5000) | Out-Null }
    $sw.Stop()
    [pscustomobject]@{
        ExitCode = if ($finished) { $p.ExitCode } else { -999 }
        Seconds  = [math]::Round($sw.Elapsed.TotalSeconds, 2)
        StdOut   = $outTask.Result
        StdErr   = $errTask.Result
        TimedOut = -not $finished
    }
}

function Get-TailLines([string]$Text, [int]$Count = 8) {
    if (-not $Text) { return '' }
    $lines = $Text -split "`r?`n" | Where-Object { $_.Trim() -ne '' }
    return (($lines | Select-Object -Last $Count) -join "`n")
}

# ---------------------------------------------------------------- pobieranie

function Get-RemoteFile([string]$Url, [string]$Dest) {
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (Test-Path $curl) {
        & $curl -L --fail --retry 3 --retry-delay 2 -# -o $Dest $Url
        if ($LASTEXITCODE -eq 0 -and (Test-Path $Dest)) { return $true }
    }
    try {
        Invoke-WebRequest -Uri $Url -OutFile $Dest -UseBasicParsing
        return (Test-Path $Dest)
    } catch {
        Add-ErrorLog "pobieranie $Url" $_
        return $false
    }
}

$script:ToolSpecs = @(
    @{ Name = 'uv';     Exe = 'uv.exe';     Zip = $true;  Url = 'https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip' }
    # Stabilna 8.1 (NVENC: sterownik NVIDIA >= 570); nocny build wymaga >= 610, wiec tylko jako zapas.
    @{ Name = 'ffmpeg'; Exe = 'ffmpeg.exe'; Zip = $true;  Url = 'https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-n8.1-latest-win64-gpl-8.1.zip'
       Fallback = 'https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/ffmpeg-master-latest-win64-gpl.zip' }
    @{ Name = 'yt-dlp'; Exe = 'yt-dlp.exe'; Zip = $false; Url = 'https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp.exe' }
    @{ Name = 'deno';   Exe = 'deno.exe';   Zip = $true;  Url = 'https://github.com/denoland/deno/releases/latest/download/deno-x86_64-pc-windows-msvc.zip' }
)

function Find-ToolExe([string]$Name, [string]$Exe) {
    $dir = Join-Path $script:ToolsDir $Name
    if (-not (Test-Path $dir)) { return $null }
    $f = Get-ChildItem -Path $dir -Recurse -Filter $Exe -File -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($f) { return $f.FullName }
    return $null
}

# Pobiera brakujace narzedzia do _robocze\narzedzia (nic nie instaluje w systemie).
function Install-Tools([string[]]$Names) {
    foreach ($spec in $script:ToolSpecs) {
        if ($Names -and ($Names -notcontains $spec.Name)) { continue }
        $existing = Find-ToolExe $spec.Name $spec.Exe
        if ($existing) { $script:Tool[$spec.Name] = $existing; Write-Ok "$($spec.Name) juz jest"; continue }
        $dir = Join-Path $script:ToolsDir $spec.Name
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
        Write-Info "Pobieram $($spec.Name)..."
        if ($spec.Zip) {
            $zip = Join-Path $dir 'pobrane.zip'
            $got = Get-RemoteFile $spec.Url $zip
            if (-not $got -and $spec.Fallback) { Write-Warn2 'Probuje alternatywny adres...'; $got = Get-RemoteFile $spec.Fallback $zip }
            if ($got) {
                try { Expand-Archive -Path $zip -DestinationPath $dir -Force; Remove-Item $zip -Force }
                catch { Add-ErrorLog "rozpakowanie $($spec.Name)" $_ }
            }
        } else {
            [void](Get-RemoteFile $spec.Url (Join-Path $dir $spec.Exe))
        }
        $exe = Find-ToolExe $spec.Name $spec.Exe
        if ($exe) { $script:Tool[$spec.Name] = $exe; Write-Ok "$($spec.Name) gotowe" }
        else { Write-Bad "Nie udalo sie pobrac $($spec.Name)" }
    }
    # yt-dlp szuka ffmpeg i deno w PATH
    foreach ($n in 'ffmpeg', 'deno', 'uv') {
        if ($script:Tool[$n]) {
            $d = Split-Path -Parent $script:Tool[$n]
            if (($env:PATH -split ';') -notcontains $d) { $env:PATH = "$d;$env:PATH" }
        }
    }
    if ($script:Tool['ffmpeg']) { $script:Tool['ffprobe'] = Join-Path (Split-Path -Parent $script:Tool['ffmpeg']) 'ffprobe.exe' }
    # uv trzyma Pythona i cache w naszym folderze roboczym
    $env:UV_CACHE_DIR = Join-Path $script:WorkDir 'uv-cache'
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $script:WorkDir 'python'
    $env:UV_PYTHON_PREFERENCE = 'only-managed'
}

# ---------------------------------------------------------------- wyniki

# Usuwa nazwe uzytkownika i komputera z plikow tekstowych wynikow.
function Protect-Results([string]$Dir) {
    $pairs = @()
    if ($env:USERPROFILE) { $pairs += , @($env:USERPROFILE, '<PROFIL>') }
    if ($env:USERNAME -and $env:USERNAME.Length -ge 3) { $pairs += , @($env:USERNAME, '<UZYTKOWNIK>') }
    if ($env:COMPUTERNAME -and $env:COMPUTERNAME.Length -ge 3) { $pairs += , @($env:COMPUTERNAME, '<KOMPUTER>') }
    $files = Get-ChildItem -Path $Dir -Recurse -File -Include *.txt, *.json, *.csv, *.log, *.xml, *.otio, *.fcpxml, *.edl, *.srt -ErrorAction SilentlyContinue
    foreach ($f in $files) {
        try {
            $text = [IO.File]::ReadAllText($f.FullName)
            foreach ($p in $pairs) {
                foreach ($variant in @($p[0], ($p[0] -replace '\\', '\\'), ($p[0] -replace '\\', '/'))) {
                    $text = [regex]::Replace($text, [regex]::Escape($variant), $p[1], 'IgnoreCase')
                }
            }
            [IO.File]::WriteAllText($f.FullName, $text, (New-Object Text.UTF8Encoding $false))
        } catch {}
    }
}

function New-ResultsZip([string]$Dir, [string]$Name) {
    $desktop = [Environment]::GetFolderPath('Desktop')
    $zip = Join-Path $desktop "$Name.zip"
    if (Test-Path $zip) { Remove-Item $zip -Force }
    Compress-Archive -Path (Join-Path $Dir '*') -DestinationPath $zip -CompressionLevel Optimal
    return $zip
}
