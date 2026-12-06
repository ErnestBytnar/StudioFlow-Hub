# StudioFlow Hub - Etap 0 - glowny zestaw testow stanowiska.
# Uruchamiany przez 1_TESTY_GLOWNE.bat.
#   -SelfTest          tylko kroki 1-3 (bez pobierania i bez pytan)
#   -Only a,b          tylko wybrane kroki (np. -Only ffmpeg_sprzet,youtube); narzedzia dociagane automatycznie
#   -AutoYes           odpowiedz "tak" na pytania T/N (do testow automatycznych)
#   -CameraFile sciezka  plik z aparatu bez okna wyboru (krok 6)
param([switch]$SelfTest, [string[]]$Only, [switch]$AutoYes, [string]$CameraFile)

. (Join-Path $PSScriptRoot 'common.ps1')
$script:AutoYes = [bool]$AutoYes

$ts = Get-Date -Format 'yyyyMMdd_HHmm'
$Results = Join-Path $script:Root "_wyniki\testy_$ts"
New-Item -ItemType Directory -Force -Path $Results | Out-Null
$script:ErrorLog = Join-Path $Results 'bledy.log'
try { Start-Transcript -Path (Join-Path $Results 'konsola.txt') -Force | Out-Null } catch {}

$Summary = [ordered]@{ wersja_testow = '1.0'; start = (Get-Date).ToString('s'); kroki = [ordered]@{} }
$Manifest = New-Object System.Collections.ArrayList   # media dla testu Resolve
function Add-Media([string]$Label, [string]$Path, [string]$Kind, [string]$For = '') {
    if ($Path -and (Test-Path $Path)) {
        [void]$Manifest.Add([ordered]@{ label = $Label; path = $Path; kind = $Kind; for = $For })
    }
}
function Set-StepResult([string]$Name, $Value) { $Summary.kroki[$Name] = $Value; Save-Json $Summary (Join-Path $Results 'podsumowanie.json') }

# ============================================================== KROK 1: system
function Step-System {
    Write-Header 'KROK 1/10 - Informacje o komputerze'
    $cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
    $cs = Get-CimInstance Win32_ComputerSystem
    $os = Get-CimInstance Win32_OperatingSystem
    $ram = Get-CimInstance Win32_PhysicalMemory
    $gpus = Get-CimInstance Win32_VideoController
    $battery = Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue
    $chassis = (Get-CimInstance Win32_SystemEnclosure -ErrorAction SilentlyContinue).ChassisTypes
    $disks = @()
    try { $disks = Get-PhysicalDisk | Select-Object FriendlyName, MediaType, BusType, @{n = 'SizeGB'; e = { [math]::Round($_.Size / 1GB) } } } catch {}
    $vols = Get-Volume -ErrorAction SilentlyContinue | Where-Object { $_.DriveLetter } |
        Select-Object DriveLetter, FileSystemLabel, FileSystem, @{n = 'SizeGB'; e = { [math]::Round($_.Size / 1GB) } }, @{n = 'FreeGB'; e = { [math]::Round($_.SizeRemaining / 1GB) } }
    $power = (& powercfg /getactivescheme) -join ' '

    $gpuList = @($gpus | ForEach-Object { [ordered]@{ nazwa = $_.Name; sterownik = $_.DriverVersion; status = $_.Status } })
    $intelGpu = @($gpus | Where-Object { $_.Name -match 'Intel' })
    $cpuName = ($cpu.Name -replace '\s+', ' ').Trim()

    $info = [ordered]@{
        cpu = [ordered]@{ nazwa = $cpuName; rdzenie = $cpu.NumberOfCores; watki = $cpu.NumberOfLogicalProcessors; max_mhz = $cpu.MaxClockSpeed }
        cpu_wariant_KF = ($cpuName -match '\d{4,5}KF\b')
        intel_igpu_widoczne = ($intelGpu.Count -gt 0)
        ram_gb = [math]::Round($cs.TotalPhysicalMemory / 1GB, 1)
        ram_moduly = @($ram | ForEach-Object { [ordered]@{ gb = [math]::Round($_.Capacity / 1GB); mhz = $_.Speed; producent = $_.Manufacturer } })
        gpu = $gpuList
        laptop = [bool]$battery
        obudowa_typy = $chassis
        system = [ordered]@{ nazwa = $os.Caption; wersja = $os.Version; build = $os.BuildNumber }
        dyski_fizyczne = @($disks)
        partycje = @($vols)
        plan_zasilania = $power
    }
    Save-Json $info (Join-Path $Results '01_system.json')

    Write-Info "Procesor: $cpuName ($($cpu.NumberOfCores) rdzeni / $($cpu.NumberOfLogicalProcessors) watkow)"
    Write-Info "RAM: $($info.ram_gb) GB"
    foreach ($g in $gpuList) { Write-Info "Grafika: $($g.nazwa)" }
    if ($info.intel_igpu_widoczne) { Write-Ok 'Grafika zintegrowana Intel jest widoczna (Quick Sync mozliwy).' }
    elseif ($info.cpu_wariant_KF) { Write-Warn2 'Procesor w wariancie KF - brak grafiki zintegrowanej (brak Quick Sync).' }
    else { Write-Warn2 'Grafika Intel NIE jest widoczna. Mozliwe, ze jest wylaczona w BIOS (to sprawdzimy pozniej).' }
    Write-Info ("Typ komputera: " + $(if ($info.laptop) { 'laptop' } else { 'stacjonarny' }))
    return [ordered]@{ cpu = $cpuName; ram_gb = $info.ram_gb; intel_igpu = $info.intel_igpu_widoczne; laptop = $info.laptop }
}

# ============================================================== KROK 2: NVIDIA
function Step-Nvidia {
    Write-Header 'KROK 2/10 - Karta graficzna NVIDIA'
    $smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
    if (-not $smi) { Write-Bad 'Nie znaleziono nvidia-smi (sterownik NVIDIA?).'; return @{ ok = $false } }
    $q = Invoke-Native $smi.Source @('--query-gpu=name,driver_version,memory.total,memory.used,pcie.link.gen.max,pcie.link.width.max,power.limit', '--format=csv') 30
    $full = Invoke-Native $smi.Source @('-q') 30
    Save-Text ($q.StdOut + "`n`n" + $full.StdOut) (Join-Path $Results '02_nvidia.txt')
    Write-Info ($q.StdOut.Trim() -split "`n" | Select-Object -Last 1)
    return @{ ok = ($q.ExitCode -eq 0); csv = $q.StdOut.Trim() }
}

# ============================================================== KROK 3: instalacja Resolve
function Step-ResolveInstall {
    Write-Header 'KROK 3/10 - Instalacja DaVinci Resolve'
    $exe = 'C:\Program Files\Blackmagic Design\DaVinci Resolve\Resolve.exe'
    $dll = 'C:\Program Files\Blackmagic Design\DaVinci Resolve\fusionscript.dll'
    $dev = Join-Path $env:ProgramData 'Blackmagic Design\DaVinci Resolve\Support\Developer'
    $scripting = Join-Path $dev 'Scripting'
    $wfi = Join-Path $dev 'Workflow Integrations'
    $userScripts = Join-Path $env:APPDATA 'Blackmagic Design\DaVinci Resolve\Support\Fusion\Scripts'

    $r = [ordered]@{
        resolve_exe = (Test-Path $exe)
        wersja_pliku = $null
        fusionscript_dll = (Test-Path $dll)
        folder_developer = @()
        scripting_readme = (Test-Path (Join-Path $scripting 'README.txt'))
        scripting_przyklady = @()
        workflow_integrations = @()
        foldery_skryptow_uzytkownika = (Test-Path $userScripts)
    }
    if ($r.resolve_exe) {
        $vi = (Get-Item $exe).VersionInfo
        $r.wersja_pliku = "$($vi.ProductName) $($vi.ProductVersion) (plik $($vi.FileVersion))"
        Write-Ok "Znaleziono: $($r.wersja_pliku)"
    } else { Write-Bad 'Nie znaleziono Resolve w domyslnej lokalizacji.' }

    if (Test-Path $dev) { $r.folder_developer = @(Get-ChildItem $dev -Directory | ForEach-Object Name) }
    if ($r.scripting_readme) {
        Copy-Item (Join-Path $scripting 'README.txt') (Join-Path $Results '03_resolve_api_README.txt') -Force
        $r.scripting_przyklady = @(Get-ChildItem (Join-Path $scripting 'Examples') -File -ErrorAction SilentlyContinue | ForEach-Object Name)
        # Szybki indeks: linie dokumentacji API ze slowami kluczowymi waznymi dla Hub.
        $keywords = 'Python', 'Reframe', 'Transcri', 'Subtitle', 'Caption', 'SceneCut', 'DetectScene', 'AutoSync', 'LinkProxy', 'Proxy',
            'FusionComp', 'InsertFusion', 'InsertTitle', 'ImportTimelineFromFile', 'EXPORT_', 'Export(', 'AddMarker', 'CustomData',
            'GrabStill', 'ExportStills', 'RenderPreset', 'AddRenderJob', 'SetProperty', 'Keyframe', 'Voice', 'Magic', 'IntelliScript',
            'Smart', 'Stabiliz', 'AI ', 'Audio', 'Multicam', 'OTIO', 'Cloud'
        $lines = Get-Content (Join-Path $scripting 'README.txt') -Encoding UTF8
        $hits = for ($i = 0; $i -lt $lines.Count; $i++) {
            foreach ($k in $keywords) { if ($lines[$i] -like "*$k*") { '{0,5}: {1}' -f ($i + 1), $lines[$i].Trim(); break } }
        }
        Save-Text ($hits -join "`r`n") (Join-Path $Results '03_resolve_api_slowa_kluczowe.txt')
        Write-Ok "Skopiowano dokumentacje API ($($lines.Count) linii)."
    } else { Write-Warn2 'Brak README API skryptowego.' }
    if (Test-Path $wfi) {
        $r.workflow_integrations = @(Get-ChildItem $wfi -Recurse -Depth 2 -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName.Substring($wfi.Length) })
        $wfiReadme = Get-ChildItem $wfi -Recurse -Filter 'README*' -File -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($wfiReadme) { Copy-Item $wfiReadme.FullName (Join-Path $Results '03_workflow_integrations_README.txt') -Force }
    }
    Save-Json $r (Join-Path $Results '03_resolve_instalacja.json')
    return [ordered]@{ zainstalowany = $r.resolve_exe; wersja = $r.wersja_pliku; api_readme = $r.scripting_readme }
}

# ============================================================== KROK 4: narzedzia
function Step-Tools {
    Write-Header 'KROK 4/10 - Pobranie narzedzi testowych'
    Write-Info 'Do folderu _robocze (nic nie jest instalowane w systemie) zostana pobrane:'
    Write-Info '  - FFmpeg (~150 MB)  - testy kodekow i dekodowania sprzetowego'
    Write-Info '  - yt-dlp + Deno (~60 MB) - test pobierania z YouTube'
    Write-Info '  - uv (~20 MB) + Python (~30 MB) - test polaczenia z Resolve'
    if (-not (Read-YesNo 'Pobrac narzedzia? (bez nich wiekszosc testow zostanie pominieta)')) { return @{ pobrane = $false } }
    Install-Tools @('uv', 'ffmpeg', 'yt-dlp', 'deno')
    $ver = [ordered]@{}
    if ($script:Tool['ffmpeg']) { $ver.ffmpeg = ((Invoke-Native $script:Tool['ffmpeg'] @('-version') 30).StdOut -split "`n")[0].Trim() }
    if ($script:Tool['yt-dlp']) { $ver.yt_dlp = (Invoke-Native $script:Tool['yt-dlp'] @('--version') 60).StdOut.Trim() }
    if ($script:Tool['uv']) { $ver.uv = (Invoke-Native $script:Tool['uv'] @('--version') 30).StdOut.Trim() }
    if ($script:Tool['deno']) { $ver.deno = ((Invoke-Native $script:Tool['deno'] @('--version') 30).StdOut -split "`n")[0].Trim() }
    return [ordered]@{ pobrane = $true; wersje = $ver }
}

# ============================================================== KROK 5: FFmpeg / sprzet
function Test-Decode([string]$File, [string]$Accel, [int]$LimitSec = 0) {
    $a = @('-hide_banner', '-nostdin', '-y', '-v', 'verbose')
    switch ($Accel) {
        'cuda'      { $a += '-hwaccel', 'cuda', '-hwaccel_output_format', 'cuda' }
        'qsv'       { $a += '-hwaccel', 'qsv', '-hwaccel_output_format', 'qsv' }
        'd3d11va_0' { $a += '-hwaccel', 'd3d11va', '-hwaccel_device', '0', '-hwaccel_output_format', 'd3d11' }
        'd3d11va_1' { $a += '-hwaccel', 'd3d11va', '-hwaccel_device', '1', '-hwaccel_output_format', 'd3d11' }
    }
    if ($LimitSec -gt 0) { $a += '-t', "$LimitSec" }
    $a += '-i', $File, '-f', 'null', '-'
    $r = Invoke-Native $script:Tool['ffmpeg'] $a 300
    if ($Accel -eq 'cpu') {
        $works = ($r.ExitCode -eq 0)
    } else {
        # FFmpeg potrafi po cichu przejsc na dekodowanie programowe. Liczy sie tylko to,
        # czy klatki wychodza w formacie GPU (cuda / qsv / d3d11).
        $hw = @{ cuda = 'cuda'; qsv = 'qsv'; d3d11va_0 = 'd3d11'; d3d11va_1 = 'd3d11' }[$Accel]
        $works = ($r.ExitCode -eq 0) -and (($r.StdErr -match "pixfmt:$hw\b") -or ($r.StdErr -match "wrapped_avframe[^\r\n]*\b$hw\("))
    }
    $device = if ($r.StdErr -match 'Using device [^(]*\(([^)]+)\)') { $Matches[1] } else { $null }
    [ordered]@{ akceleracja = $Accel; dziala = [bool]$works; urzadzenie = $device; sekundy = $r.Seconds; kod_wyjscia = $r.ExitCode
                koncowka_logu = (Get-TailLines ($r.StdErr -replace '(?m)^.*(Input stream|Output stream|packets read).*$', '') 4) }
}

function Step-FFmpeg {
    Write-Header 'KROK 5/10 - Kodeki i dekodowanie sprzetowe (NVIDIA / Intel Quick Sync)'
    if (-not $script:Tool['ffmpeg']) { Write-Warn2 'Brak FFmpeg - pomijam.'; return @{ pominiety = $true } }
    $ff = $script:Tool['ffmpeg']
    $res = [ordered]@{}
    $res.hwaccels = ((Invoke-Native $ff @('-hide_banner', '-hwaccels') 30).StdOut -split "`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ -and $_ -notmatch 'Hardware' })
    $enc = (Invoke-Native $ff @('-hide_banner', '-encoders') 30).StdOut
    $res.enkodery_w_ffmpeg = @('h264_nvenc', 'hevc_nvenc', 'av1_nvenc', 'h264_qsv', 'hevc_qsv', 'av1_qsv') | Where-Object { $enc -match "\b$_\b" }

    # Syntetyczne pliki testowe (5 s, 1080p) - 4:2:2 10-bit to format z aparatow Sony.
    $synth = [ordered]@{
        'h264_420_8bit'   = @('-pix_fmt', 'yuv420p', '-c:v', 'libx264', '-preset', 'ultrafast')
        'hevc_420_10bit'  = @('-pix_fmt', 'yuv420p10le', '-c:v', 'libx265', '-preset', 'ultrafast', '-x265-params', 'log-level=error')
        'h264_422_10bit'  = @('-pix_fmt', 'yuv422p10le', '-c:v', 'libx264', '-preset', 'ultrafast', '-profile:v', 'high422')
        'hevc_422_10bit'  = @('-pix_fmt', 'yuv422p10le', '-c:v', 'libx265', '-preset', 'ultrafast', '-x265-params', 'log-level=error')
    }
    Write-Info 'Tworze pliki testowe...'
    $res.dekodowanie = [ordered]@{}
    foreach ($name in $synth.Keys) {
        $out = Join-Path $script:MediaDir "synth_$name.mp4"
        if (-not (Test-Path $out)) {
            $args1 = @('-hide_banner', '-nostdin', '-y', '-f', 'lavfi', '-i', 'testsrc2=size=1920x1080:rate=25', '-t', '5') + $synth[$name] + @($out)
            [void](Invoke-Native $ff $args1 300)
        }
        if (-not (Test-Path $out)) { Write-Bad "Nie powstal plik $name"; continue }
        Add-Media "synth_$name" $out 'video'
        $row = @()
        foreach ($acc in 'cpu', 'cuda', 'qsv', 'd3d11va_0', 'd3d11va_1') {
            $t = Test-Decode $out $acc
            $row += $t
        }
        $res.dekodowanie[$name] = $row
        $line = ($row | ForEach-Object { '{0}={1}' -f $_.akceleracja, $(if ($_.dziala) { 'TAK' } else { 'nie' }) }) -join '  '
        Write-Info ('{0,-16} {1}' -f $name, $line)
    }

    Write-Info 'Test szybkosci kodowania (10 s, 1080p30)...'
    $res.kodowanie_fps = [ordered]@{}
    foreach ($e in @('libx264', 'h264_nvenc', 'hevc_nvenc', 'av1_nvenc', 'h264_qsv', 'hevc_qsv', 'av1_qsv')) {
        $extra = if ($e -eq 'libx264') { @('-preset', 'veryfast') } else { @() }
        $a = @('-hide_banner', '-nostdin', '-y', '-f', 'lavfi', '-i', 'testsrc2=size=1920x1080:rate=30', '-t', '10', '-c:v', $e) + $extra + @('-f', 'null', '-')
        $r = Invoke-Native $ff $a 300
        $ok = ($r.ExitCode -eq 0)
        $res.kodowanie_fps[$e] = if ($ok -and $r.Seconds -gt 0) { [math]::Round(300 / $r.Seconds, 1) } else { 'nie dziala: ' + (Get-TailLines $r.StdErr 2) }
        Write-Info ('{0,-12} {1}' -f $e, $(if ($ok) { "$($res.kodowanie_fps[$e]) kl/s" } else { 'nie dziala' }))
        if (-not $ok -and $r.StdErr -match 'minimum required Nvidia driver for nvenc is ([\d\.]+)') {
            $res.nvenc_wymagany_sterownik = $Matches[1]
        }
    }
    if ($res.Contains('nvenc_wymagany_sterownik')) {
        Write-Warn2 "NVENC wymaga sterownika NVIDIA $($res.nvenc_wymagany_sterownik) lub nowszego - warto zaktualizowac sterownik (Studio Driver)."
    }
    Save-Json $res (Join-Path $Results '05_ffmpeg_sprzet.json')
    $q422 = @($res.dekodowanie['hevc_422_10bit'] | Where-Object { $_.akceleracja -eq 'qsv' -and $_.dziala }).Count -gt 0
    if ($q422) { Write-Ok 'Intel Quick Sync dekoduje HEVC 4:2:2 10-bit - bardzo dobra wiadomosc.' }
    else { Write-Warn2 'Quick Sync nie zadzialal dla 4:2:2 (brak iGPU, wylaczone w BIOS albo brak sterownika Intel).' }
    return [ordered]@{ qsv_422 = $q422; enkodery = $res.enkodery_w_ffmpeg }
}

# ============================================================== KROK 6: plik z aparatu
function Step-Camera {
    Write-Header 'KROK 6/10 - Plik z aparatu Sony ZV-E10 II'
    Write-Info 'Wskaz ORYGINALNY plik wideo z karty aparatu (najlepiej nagrany w typowych ustawieniach, 1-5 min).'
    Write-Info 'Plik nie jest kopiowany ani wysylany - odczytujemy tylko parametry i mierzymy dekodowanie.'
    if (-not $script:Tool['ffmpeg']) { Write-Warn2 'Brak FFmpeg - pomijam.'; return @{ pominiety = $true } }
    if ($CameraFile) { $file = $CameraFile }
    else {
        if (-not (Read-YesNo 'Masz pod reka taki plik?')) { return @{ pominiety = $true } }
        $file = Select-FileDialog 'Wybierz oryginalny plik z aparatu Sony'
    }
    if (-not $file) { Write-Warn2 'Nie wybrano pliku.'; return @{ pominiety = $true } }

    $probe = Invoke-Native $script:Tool['ffprobe'] @('-v', 'error', '-show_format', '-show_streams', '-of', 'json', $file) 120
    Save-Text $probe.StdOut (Join-Path $Results '06_aparat_ffprobe.json')
    $summary = [ordered]@{ plik_rozszerzenie = [IO.Path]::GetExtension($file); rozmiar_mb = [math]::Round((Get-Item $file).Length / 1MB) }
    try {
        $pj = $probe.StdOut | ConvertFrom-Json
        $v = $pj.streams | Where-Object { $_.codec_type -eq 'video' } | Select-Object -First 1
        $au = $pj.streams | Where-Object { $_.codec_type -eq 'audio' } | Select-Object -First 1
        $summary.kodek = "$($v.codec_name) / $($v.profile)"
        $summary.pix_fmt = $v.pix_fmt
        $summary.rozdzielczosc = "$($v.width)x$($v.height)"
        $summary.fps = "$($v.r_frame_rate) (srednio $($v.avg_frame_rate))"
        $summary.bitrate_mbps = if ($pj.format.bit_rate) { [math]::Round([double]$pj.format.bit_rate / 1e6, 1) } else { $null }
        $summary.kolor = "$($v.color_primaries) / $($v.color_transfer) / $($v.color_space)"
        $summary.audio = if ($au) { "$($au.codec_name) $($au.sample_rate) Hz, $($au.channels) kan." } else { 'brak' }
        $summary.czas_s = [math]::Round([double]$pj.format.duration, 1)
        foreach ($k in $summary.Keys) { Write-Info ('{0,-18} {1}' -f $k, $summary[$k]) }
    } catch { Add-ErrorLog 'analiza ffprobe' $_ }

    # Plik XML Sony z metadanymi (np. C0001M01.XML) - zawiera m.in. profil obrazu (S-Log3 itp.)
    $base = [IO.Path]::GetFileNameWithoutExtension($file)
    $xml = Get-ChildItem -Path (Split-Path -Parent $file) -Filter "$base*.XML" -File -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($xml) { Copy-Item $xml.FullName (Join-Path $Results '06_aparat_metadane_sony.xml') -Force; $summary.xml_sony = $true; Write-Ok 'Znaleziono plik metadanych Sony (XML).' }
    else { $summary.xml_sony = $false; Write-Info 'Brak pliku XML Sony obok (to normalne, jesli plik byl kopiowany bez struktury karty).' }

    Write-Info 'Mierze dekodowanie 20 s materialu (CPU / NVIDIA / Intel)...'
    $summary.dekodowanie_20s = @()
    $limit = 20.0
    if ($summary.Contains('czas_s') -and $summary.czas_s) { $limit = [math]::Min(20.0, [double]$summary.czas_s) }
    foreach ($acc in 'cpu', 'cuda', 'qsv') {
        $t = Test-Decode $file $acc 20
        $t.szybkosc_x_realtime = if ($t.dziala -and $t.sekundy -gt 0) { [math]::Round($limit / $t.sekundy, 1) } else { $null }
        $summary.dekodowanie_20s += $t
        Write-Info ('{0,-6} {1}' -f $acc, $(if ($t.dziala) { "$($t.szybkosc_x_realtime)x czasu rzeczywistego" } else { 'nie dziala' }))
    }
    Add-Media 'camera' $file 'video'

    Write-Info 'Tworze proxy przez NVENC (test szybkosci i pod test podpinania proxy w Resolve)...'
    $proxy = Join-Path $script:MediaDir "proxy_$base.mp4"
    $r = Invoke-Native $script:Tool['ffmpeg'] @('-hide_banner', '-nostdin', '-y', '-i', $file, '-vf', 'scale=-2:540', '-c:v', 'h264_nvenc', '-preset', 'p4', '-b:v', '4M', '-c:a', 'aac', '-b:a', '128k', $proxy) 1800
    $summary.proxy_nvenc = [ordered]@{ ok = ($r.ExitCode -eq 0); sekundy = $r.Seconds; szybkosc_x_realtime = if ($r.ExitCode -eq 0 -and $r.Seconds -gt 0) { [math]::Round($summary.czas_s / $r.Seconds, 1) } else { $null } }
    if ($r.ExitCode -eq 0) { Write-Ok "Proxy NVENC: $($summary.proxy_nvenc.szybkosc_x_realtime)x czasu rzeczywistego" }
    else {
        Write-Warn2 'Proxy przez NVENC nie powstalo - robie zapasowe na procesorze (do testu w Resolve).'
        $summary.proxy_nvenc.blad = Get-TailLines $r.StdErr 4
        $r = Invoke-Native $script:Tool['ffmpeg'] @('-hide_banner', '-nostdin', '-y', '-i', $file, '-vf', 'scale=-2:540', '-c:v', 'libx264', '-preset', 'veryfast', '-b:v', '4M', '-c:a', 'aac', '-b:a', '128k', $proxy) 1800
        $summary.proxy_cpu = [ordered]@{ ok = ($r.ExitCode -eq 0); sekundy = $r.Seconds }
    }
    if (Test-Path $proxy) { Add-Media 'camera_proxy' $proxy 'proxy' 'camera' }
    Save-Json $summary (Join-Path $Results '06_aparat_podsumowanie.json')
    return $summary
}

# ============================================================== KROK 7: YouTube
function Step-YouTube {
    Write-Header 'KROK 7/10 - Pobieranie z YouTube'
    if (-not $script:Tool['yt-dlp'] -or -not $script:Tool['uv']) { Write-Warn2 'Brak yt-dlp/uv - pomijam.'; return @{ pominiety = $true } }
    Write-Info 'Wklej link do TYPOWEGO filmu, z ktorego robisz shorty (np. odcinek podcastu, stream).'
    $url = Read-Host '  Link (Enter = pomin)'
    if ([string]::IsNullOrWhiteSpace($url)) { return @{ pominiety = $true } }
    $url = $url.Trim()
    $yt = $script:Tool['yt-dlp']
    $res = [ordered]@{}

    Write-Info 'Pobieram metadane (formaty, rozdzialy, "najczesciej odtwarzane", komentarze)... moze to potrwac 1-3 min.'
    $metaPath = Join-Path $script:MediaDir 'yt_metadane.json'
    $m = Invoke-Native $yt @('-J', '--no-playlist', '--skip-download', '--get-comments', '--extractor-args', 'youtube:max_comments=300,300,0,0', $url) 600
    Save-Text $m.StdOut $metaPath
    Save-Text (Get-TailLines $m.StdErr 40) (Join-Path $Results '07_youtube_log_metadanych.txt')
    $res.metadane_ok = ($m.ExitCode -eq 0 -and $m.StdOut.Length -gt 100)
    $res.blokada_bot = ($m.StdErr -match 'Sign in to confirm|not a bot')
    $res.ostrzezenie_js = ($m.StdErr -match 'JavaScript|JS runtime|deno|EJS')

    if ($res.metadane_ok) {
        $s = Invoke-Native $script:Tool['uv'] @('run', '--no-project', '--python', '3.12', (Join-Path $PSScriptRoot 'etap0_helpers.py'), 'yt-summary', $metaPath, (Join-Path $Results '07_youtube_podsumowanie.json')) 600
        Write-Host $s.StdOut
        if ($s.ExitCode -ne 0) { Add-ErrorLog 'podsumowanie YouTube' (Get-TailLines $s.StdErr 10) }
    } else {
        Write-Bad 'Nie udalo sie pobrac metadanych.'
        if ($res.blokada_bot) { Write-Warn2 'YouTube prosi o potwierdzenie, ze nie jestes botem (wazna informacja dla projektu).' }
    }

    # Krotkie fragmenty w roznych formatach - potem sprawdzimy, ktore Resolve przyjmie.
    $dur = 0
    try { $dur = [double](($m.StdOut | Select-String -Pattern '"duration":\s*([\d\.]+)' | Select-Object -First 1).Matches[0].Groups[1].Value) } catch {}
    $section = if ($dur -gt 150) { '*60-90' } else { '*0-30' }
    $variants = [ordered]@{
        'yt_h264_aac_mp4'  = @('-f', 'bv*[vcodec^=avc1][height<=1080]+ba[acodec^=mp4a]', '--merge-output-format', 'mp4')
        'yt_av1_aac_mp4'   = @('-f', 'bv*[vcodec^=av01]+ba[acodec^=mp4a]', '--merge-output-format', 'mp4')
        'yt_av1_opus_mkv'  = @('-f', 'bv*[vcodec^=av01]+ba[acodec=opus]', '--merge-output-format', 'mkv')
        'yt_vp9_opus_webm' = @('-f', 'bv*[vcodec^=vp09]+ba[acodec=opus]', '--merge-output-format', 'webm')
        'yt_najlepszy'     = @('-f', 'bv*+ba/b')
    }
    $res.fragmenty = [ordered]@{}
    foreach ($label in $variants.Keys) {
        Get-ChildItem $script:MediaDir -Filter "$label.*" -File -ErrorAction SilentlyContinue | Remove-Item -Force
        $a = @('--no-playlist', '--no-part', '--download-sections', $section, '-o', (Join-Path $script:MediaDir "$label.%(ext)s")) + $variants[$label] + @($url)
        $r = Invoke-Native $yt $a 900
        $f = Get-ChildItem $script:MediaDir -Filter "$label.*" -File -ErrorAction SilentlyContinue | Where-Object { $_.Extension -notin '.part', '.ytdl' } | Select-Object -First 1
        $ok = [bool]$f
        $res.fragmenty[$label] = [ordered]@{ ok = $ok; plik = if ($f) { $f.Name } else { $null }; sekundy = $r.Seconds; log = if (-not $ok) { Get-TailLines $r.StdErr 4 } else { '' } }
        if ($ok) {
            Add-Media $label $f.FullName 'video'
            $p = Invoke-Native $script:Tool['ffprobe'] @('-v', 'error', '-show_entries', 'stream=codec_type,codec_name,profile,pix_fmt,width,height,r_frame_rate,avg_frame_rate', '-of', 'json', $f.FullName) 60
            $res.fragmenty[$label].ffprobe = $p.StdOut | ConvertFrom-Json
            Write-Ok "$label -> $($f.Name)"
        } else { Write-Warn2 "$label - niedostepny (to normalne dla czesci filmow)" }
    }
    Save-Json $res (Join-Path $Results '07_youtube_formaty.json')
    return [ordered]@{ metadane = $res.metadane_ok; blokada_bot = $res.blokada_bot; fragmenty = @($res.fragmenty.Keys | Where-Object { $res.fragmenty[$_].ok }) }
}

# ============================================================== KROK 8: API Resolve
function Invoke-ResolveConnect([string]$PyVer) {
    $r = Invoke-Native $script:Tool['uv'] @('run', '--no-project', '--python', $PyVer, (Join-Path $PSScriptRoot 'resolve_probe.py'), '--connect-only', '--out', $Results) 300
    $line = ($r.StdOut -split "`n" | Where-Object { $_ -like 'SFJSON:*' } | Select-Object -Last 1)
    if ($line) { return ($line.Substring(7) | ConvertFrom-Json) }
    return [pscustomobject]@{ import_ok = $false; connect_ok = $false; error = (Get-TailLines ($r.StdOut + "`n" + $r.StdErr) 6) }
}

function Step-ResolveApi {
    Write-Header 'KROK 8/10 - Polaczenie z DaVinci Resolve przez API'
    if (-not $script:Tool['uv']) { Write-Warn2 'Brak uv - pomijam.'; return @{ pominiety = $true } }
    Write-Info 'Ten test:'
    Write-Info '  1) sprawdza, czy Hub moze sterowac Resolve z zewnatrz,'
    Write-Info '  2) tworzy OSOBNY projekt testowy "StudioFlow_Test_Etap0_..." (Twoje projekty nie sa zmieniane),'
    Write-Info '  3) importuje pliki testowe, buduje timeline, markery, napisy, eksport i krotki render.'
    Write-Host ''
    Write-Warn2 'PRZED STARTEM:'
    Write-Info '  a) Zapisz swoja prace w Resolve (Ctrl+S). Najlepiej otworz pusty projekt.'
    Write-Info '  b) W Resolve: menu DaVinci Resolve > Preferences > System > General >'
    Write-Info '     "External scripting using" ustaw na "Local", zapisz i zrestartuj Resolve.'
    Write-Info '  c) Resolve musi byc uruchomiony.'
    if (-not (Read-YesNo 'Zrobione - zaczynamy test Resolve?')) { return @{ pominiety = $true } }

    for ($i = 0; $i -lt 3 -and -not (Get-Process -Name 'Resolve' -ErrorAction SilentlyContinue); $i++) {
        Write-Warn2 'Resolve nie jest uruchomiony. Uruchom go i poczekaj, az sie otworzy.'
        Wait-Enter
    }

    $chosen = $null
    $attempts = @()
    foreach ($py in '3.12', '3.11', '3.10', '3.13') {
        Write-Info "Proba polaczenia (Python $py)..."
        $c = Invoke-ResolveConnect $py
        $attempts += [ordered]@{ python = $py; import_ok = $c.import_ok; connect_ok = $c.connect_ok; blad = $c.error }
        if ($c.connect_ok) { $chosen = $py; Write-Ok "Polaczono z Resolve (Python $py): $($c.product) $($c.version)"; break }
        if ($c.import_ok) {
            Write-Warn2 'Modul API dziala, ale Resolve nie odpowiada. Sprawdz ustawienie "External scripting using: Local" i zrestartuj Resolve.'
            if (Read-YesNo 'Sprobowac jeszcze raz?') {
                $c = Invoke-ResolveConnect $py
                $attempts += [ordered]@{ python = $py; import_ok = $c.import_ok; connect_ok = $c.connect_ok; blad = $c.error; ponowna = $true }
                if ($c.connect_ok) { $chosen = $py; Write-Ok "Polaczono z Resolve (Python $py)"; }
            }
            break
        }
    }
    Save-Json $attempts (Join-Path $Results '08_resolve_proby_polaczenia.json')
    if (-not $chosen) { Write-Bad 'Nie udalo sie polaczyc z Resolve. Wyniki prob sa zapisane.'; return [ordered]@{ polaczono = $false } }

    # Pliki SRT i manifest mediow dla testu.
    $srt = Join-Path $script:MediaDir 'napisy_test.srt'
    Save-Text "1`r`n00:00:00,500 --> 00:00:02,000`r`nZażółć gęślą jaźń - test napisów`r`n`r`n2`r`n00:00:02,500 --> 00:00:04,500`r`nDrugi napis: w Łodzi i w Gdańsku`r`n" $srt
    Add-Media 'napisy_srt' $srt 'subtitle'
    $manifestPath = Join-Path $script:MediaDir 'media_manifest.json'
    Save-Json ([ordered]@{ items = @($Manifest) }) $manifestPath

    Write-Info 'Uruchamiam pelny test API (kilka minut; w trakcie padna 2-3 pytania o plynnosc odtwarzania)...'
    $argStr = ConvertTo-ArgString @('run', '--no-project', '--python', $chosen, (Join-Path $PSScriptRoot 'resolve_probe.py'), '--out', $Results, '--manifest', $manifestPath, '--render-dir', $script:MediaDir)
    $p = Start-Process -FilePath $script:Tool['uv'] -ArgumentList $argStr -NoNewWindow -PassThru
    if (-not $p.WaitForExit(30 * 60 * 1000)) {
        try { $p.Kill() } catch {}
        Write-Bad 'Test Resolve przekroczyl 30 min i zostal przerwany (czesciowe wyniki sa zapisane).'
    }
    return [ordered]@{ polaczono = $true; python = $chosen; plik_wynikow = 'resolve_probe.json' }
}

# ============================================================== KROK 9: Whisper
function Step-Whisper {
    Write-Header 'KROK 9/10 - Transkrypcja po polsku (Whisper) - OPCJONALNY'
    Write-Info 'Test pobierze ok. 5-6 GB (biblioteki CUDA + 2 modele) i potrwa 15-40 minut.'
    Write-Info 'Mierzy jakosc, szybkosc i zuzycie pamieci karty. Najlepiej zamknac Resolve na czas testu.'
    if (-not $script:Tool['uv'] -or -not $script:Tool['ffmpeg']) { Write-Warn2 'Brak uv/FFmpeg - pomijam.'; return @{ pominiety = $true } }
    $drive = (Get-Item $script:WorkDir).PSDrive
    $freeGb = [math]::Round($drive.Free / 1GB)
    Write-Info "Wolne miejsce na dysku ${drive}: $freeGb GB"
    if ($freeGb -lt 12) { Write-Warn2 'Za malo miejsca (potrzeba ok. 12 GB) - pomijam.'; return @{ pominiety = $true; powod = 'miejsce' } }
    if (-not (Read-YesNo 'Uruchomic test transkrypcji?' $false)) { return @{ pominiety = $true } }

    Write-Info 'Wskaz plik z POLSKA mowa, typowy dla Twojej pracy (np. fragment podcastu), najlepiej 3-10 min.'
    Write-Info 'Uzyte zostanie maks. 5 pierwszych minut.'
    $src = Select-FileDialog 'Wybierz plik z polska mowa (3-10 min)'
    if (-not $src) {
        $fallback = $Manifest | Where-Object { $_.label -in 'camera', 'yt_h264_aac_mp4', 'yt_najlepszy' } | Select-Object -First 1
        if ($fallback) { $src = $fallback.path; Write-Info "Uzywam pliku z wczesniejszego testu ($($fallback.label))." }
        else { Write-Warn2 'Brak pliku - pomijam.'; return @{ pominiety = $true } }
    }
    $wav = Join-Path $script:MediaDir 'whisper_audio_16k.wav'
    [void](Invoke-Native $script:Tool['ffmpeg'] @('-hide_banner', '-nostdin', '-y', '-t', '300', '-i', $src, '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'pcm_s16le', $wav) 600)
    if (-not (Test-Path $wav)) { Write-Bad 'Nie udalo sie wyciagnac audio.'; return @{ ok = $false } }

    $venv = Join-Path $script:WorkDir 'venv-whisper'
    $py = Join-Path $venv 'Scripts\python.exe'
    if (-not (Test-Path $py)) {
        Write-Info 'Tworze srodowisko i instaluje biblioteki (kilka minut)...'
        & $script:Tool['uv'] venv $venv --python 3.12
        & $script:Tool['uv'] pip install --python $py faster-whisper nvidia-cublas-cu12 'nvidia-cudnn-cu12>=9,<10' nvidia-ml-py
    }
    if (-not (Test-Path $py)) { Write-Bad 'Nie udalo sie przygotowac srodowiska.'; return @{ ok = $false } }
    $env:HF_HOME = Join-Path $script:WorkDir 'hf-cache'
    $env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'
    & $py (Join-Path $PSScriptRoot 'whisper_bench.py') --audio $wav --out (Join-Path $Results 'whisper')
    return [ordered]@{ wykonany = $true; wyniki = 'whisper\whisper_wyniki.json' }
}

# ============================================================== KROK 10: ankieta
function Step-Survey {
    Write-Header 'KROK 10/10 - Kilka pytan (mozna pominac Enterem)'
    $questions = [ordered]@{
        'zrodla_shortow'      = 'Z jakich filmow najczesciej robisz shorty (podcasty, streamy, wywiady, gaming...)?'
        'dla_kogo'            = 'Dla kogo: kanaly klientow, programy klipowe, wlasne kanaly?'
        'platformy'           = 'Na jakie platformy (YT Shorts, TikTok, Reels...)?'
        'ile_tygodniowo'      = 'Ile shortow tygodniowo (mniej wiecej)?'
        'dlugie_formy'        = 'Ile dluzszych filmow miesiecznie i jakich?'
        'klienci'             = 'Ilu stalych klientow? Czym roznia sie ich wymagania (styl napisow, formaty)?'
        'najbardziej_meczy'   = 'Ktore 3 czynnosci najbardziej Cie mecza / zabieraja najwiecej czasu?'
        'styl_napisow'        = 'Jakie napisy robisz w shortach (slowo po slowie, kolorowe, emoji...)? Robisz je w Resolve?'
        'aparat_ustawienia'   = 'ZV-E10 II: jakie ustawienia (4K/1080p, fps, S-Cinetone/S-Log3, XAVC S/HS)? Jesli nie wiesz - Enter.'
        'dostarczanie'        = 'Jak oddajesz gotowe pliki (Drive, WeTransfer, upload sam)?'
        'budzet_api'          = 'Ile mozesz miesiecznie wydac na platne AI (0 = tylko darmowe lokalne)?'
        'jezyki'              = 'Montujesz tylko po polsku, czy tez w innych jezykach?'
        'inne'                = 'Cos jeszcze, co powinnismy wiedziec?'
    }
    $answers = [ordered]@{}
    foreach ($k in $questions.Keys) { $answers[$k] = Read-Host "  $($questions[$k])`n  >" }
    Save-Json $answers (Join-Path $Results '10_ankieta.json')
    return @{ wypelniona = $true }
}

# ============================================================== przebieg
Write-Header 'StudioFlow Hub - testy stanowiska (Etap 0)'
Write-Info 'Skrypt sprawdzi komputer, Resolve, kodeki, YouTube i (opcjonalnie) transkrypcje.'
Write-Info 'Nic nie jest instalowane w systemie - narzedzia laduja w folderze _robocze obok skryptow.'
Write-Info 'Na koncu na Pulpicie pojawi sie plik ZIP z wynikami do odeslania.'
Write-Info 'Czas: 15-30 min (plus 15-40 min, jesli wlaczysz test transkrypcji).'

$steps = @(
    @{ n = 'system'; f = { Step-System } }
    @{ n = 'nvidia'; f = { Step-Nvidia } }
    @{ n = 'resolve_instalacja'; f = { Step-ResolveInstall } }
)
if (-not $SelfTest) {
    $steps += @(
        @{ n = 'narzedzia'; f = { Step-Tools } }
        @{ n = 'ffmpeg_sprzet'; f = { Step-FFmpeg } }
        @{ n = 'aparat'; f = { Step-Camera } }
        @{ n = 'youtube'; f = { Step-YouTube } }
        @{ n = 'resolve_api'; f = { Step-ResolveApi } }
        @{ n = 'whisper'; f = { Step-Whisper } }
        @{ n = 'ankieta'; f = { Step-Survey } }
    )
}
if ($Only) {
    $steps = @($steps | Where-Object { $Only -contains $_.n })
    if (-not ($Only -contains 'narzedzia')) { Install-Tools @('uv', 'ffmpeg', 'yt-dlp', 'deno') }
}
foreach ($s in $steps) {
    try { Set-StepResult $s.n (& $s.f) }
    catch { Add-ErrorLog $s.n $_; Set-StepResult $s.n @{ blad = "$_" } }
}

$Summary.koniec = (Get-Date).ToString('s')
Set-StepResult 'zakonczono' $true
try { Stop-Transcript | Out-Null } catch {}
Protect-Results $Results

if ($SelfTest -or $Only) {
    Write-Header "Tryb testowy zakonczony. Wyniki: $Results"
    exit 0
}
$zip = New-ResultsZip $Results "StudioFlow_Etap0_Testy_$ts"
Write-Header 'GOTOWE'
Write-Ok "Plik z wynikami: $zip"
Write-Info 'Wyslij ten plik osobie, ktora przygotowala testy (mail, Messenger, Drive).'
Write-Info 'Plik nie zawiera Twoich nagran - tylko parametry, pomiary i logi.'
Write-Info 'Folder _robocze (narzedzia, pobrane fragmenty) mozesz pozniej usunac.'
Start-Process explorer.exe "/select,`"$zip`""
