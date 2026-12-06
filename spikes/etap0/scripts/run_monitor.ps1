# StudioFlow Hub - Etap 0 - monitor zasobow podczas normalnego montazu w Resolve.
# Zapisuje co 2 s: VRAM/obciazenie NVIDIA (w tym enkoder/dekoder), CPU, RAM, pamiec procesu Resolve.
# Co 10 s: obciazenie silnikow GPU wg Windows (rozroznia karte NVIDIA i Intel - Quick Sync).
param([int]$Minutes = 20, [int]$IntervalSec = 2)

. (Join-Path $PSScriptRoot 'common.ps1')

$ts = Get-Date -Format 'yyyyMMdd_HHmm'
$Results = Join-Path $script:Root "_wyniki\monitor_$ts"
New-Item -ItemType Directory -Force -Path $Results | Out-Null
$script:ErrorLog = Join-Path $Results 'bledy.log'

Write-Header 'StudioFlow Hub - monitor zasobow podczas montazu'
Write-Info 'Jak to zrobic:'
Write-Info "  1. Otworz w Resolve TYPOWY projekt (najlepiej z materialem z aparatu i/lub z YouTube)."
Write-Info "  2. Pracuj normalnie przez ok. $Minutes min: odtwarzaj timeline, przewijaj, uzyj Fusion,"
Write-Info '     odszumiania, napisow - tak jak zwykle. Zrob tez krotki render.'
Write-Info '  3. Skrypt sam sie zakonczy. Mozesz przerwac wczesniej klawiszem Q (w tym oknie).'
Write-Info 'Zapisywane sa tylko liczby (pamiec, obciazenie) - zadnych nazw projektow ani plikow.'
Wait-Enter 'Nacisnij Enter, aby zaczac pomiar'

$smi = (Get-Command nvidia-smi -ErrorAction SilentlyContinue).Source
$gpuCsv = Join-Path $Results 'gpu_nvidia.csv'
$sysCsv = Join-Path $Results 'system.csv'
$engCsv = Join-Path $Results 'gpu_silniki_windows.csv'
'czas,vram_uzyte_mb,vram_calkowite_mb,gpu_proc,enkoder_proc,dekoder_proc,temp_c,moc_w' | Set-Content -Path $gpuCsv -Encoding UTF8
'czas,cpu_proc,ram_wolne_mb,resolve_ram_mb,resolve_watki,hub_resolve_dziala' | Set-Content -Path $sysCsv -Encoding UTF8
'czas,adapter_luid,typ_silnika,obciazenie_proc' | Set-Content -Path $engCsv -Encoding UTF8

# Mapowanie LUID -> nazwa karty nie jest dostepne prosto; zapisujemy liste kart do interpretacji.
Get-CimInstance Win32_VideoController | Select-Object Name, DriverVersion, PNPDeviceID |
    ConvertTo-Json | Set-Content -Path (Join-Path $Results 'karty_graficzne.json') -Encoding UTF8

$startTime = Get-Date
$end = (Get-Date).AddMinutes($Minutes)
$tick = 0
$stats = @{ vram_max = 0; vram_sum = 0; gpu_max = 0; dec_max = 0; cpu_max = 0; ram_free_min = [double]::MaxValue; resolve_ram_max = 0; n = 0 }
Write-Info "Pomiar trwa do $($end.ToString('HH:mm')). Q = zakoncz."

while ((Get-Date) -lt $end) {
    $now = (Get-Date).ToString('HH:mm:ss')
    $vram = 0
    $p = @('0', '0', '0', '0', '0', '0', '0')
    if ($smi) {
        $line = (& $smi '--query-gpu=memory.used,memory.total,utilization.gpu,utilization.encoder,utilization.decoder,temperature.gpu,power.draw' '--format=csv,noheader,nounits' 2>$null | Select-Object -First 1)
        if ($line) {
            Add-Content -Path $gpuCsv -Value "$now,$($line -replace '\s', '')" -Encoding UTF8
            $p = $line -split ',' | ForEach-Object { $_.Trim() }
            $vram = [double]$p[0]
            $stats.vram_max = [math]::Max($stats.vram_max, $vram); $stats.vram_sum += $vram
            $stats.gpu_max = [math]::Max($stats.gpu_max, [double]$p[2])
            $stats.dec_max = [math]::Max($stats.dec_max, [double]$p[4])
        }
    }
    $cpu = (Get-CimInstance Win32_PerfFormattedData_PerfOS_Processor -Filter "Name='_Total'" -ErrorAction SilentlyContinue).PercentProcessorTime
    $freeMb = [math]::Round((Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1KB)
    $res = Get-Process -Name 'Resolve' -ErrorAction SilentlyContinue | Select-Object -First 1
    $resMb = if ($res) { [math]::Round($res.WorkingSet64 / 1MB) } else { 0 }
    $resThreads = if ($res) { $res.Threads.Count } else { 0 }
    Add-Content -Path $sysCsv -Value "$now,$cpu,$freeMb,$resMb,$resThreads,$([bool]$res)" -Encoding UTF8
    $stats.cpu_max = [math]::Max($stats.cpu_max, [double]$cpu)
    $stats.ram_free_min = [math]::Min($stats.ram_free_min, $freeMb)
    $stats.resolve_ram_max = [math]::Max($stats.resolve_ram_max, $resMb)
    $stats.n++

    if ($tick % [math]::Max(1, [int](10 / $IntervalSec)) -eq 0) {
        try {
            $samples = (Get-Counter '\GPU Engine(*)\Utilization Percentage' -ErrorAction Stop).CounterSamples
            $agg = @{}
            foreach ($s in $samples) {
                if ($s.InstanceName -match 'luid_(0x[0-9a-f]+_0x[0-9a-f]+).*engtype_(.+)$') {
                    $key = "$($Matches[1]),$($Matches[2])"
                    if (-not $agg.ContainsKey($key)) { $agg[$key] = 0 }
                    $agg[$key] += $s.CookedValue
                }
            }
            foreach ($k in $agg.Keys) { if ($agg[$k] -gt 0.5) { Add-Content -Path $engCsv -Value "$now,$k,$([math]::Round($agg[$k], 1))" -Encoding UTF8 } }
        } catch {}
    }

    $mins = [math]::Round(($end - (Get-Date)).TotalMinutes, 1)
    Write-Host ("`r  {0}  VRAM {1} MB | GPU {2}% | CPU {3}% | wolny RAM {4} MB | Resolve {5} MB | zostalo {6} min   " -f $now, $vram, $p[2], $cpu, $freeMb, $resMb, $mins) -NoNewline
    $tick++
    $deadline = (Get-Date).AddSeconds($IntervalSec)
    $quit = $false
    while ((Get-Date) -lt $deadline) {
        try { if ([Console]::KeyAvailable) { $k = [Console]::ReadKey($true); if ($k.Key -eq 'Q') { $quit = $true; break } } } catch {}
        Start-Sleep -Milliseconds 100
    }
    if ($quit) { break }
}
Write-Host ''

$summary = [ordered]@{
    minuty = [math]::Round(((Get-Date) - $startTime).TotalMinutes, 1)
    liczba_probek = $stats.n
    vram_max_mb = $stats.vram_max
    vram_srednio_mb = if ($stats.n) { [math]::Round($stats.vram_sum / $stats.n) } else { 0 }
    gpu_max_proc = $stats.gpu_max
    dekoder_nvidia_max_proc = $stats.dec_max
    cpu_max_proc = $stats.cpu_max
    ram_wolny_min_mb = $stats.ram_free_min
    resolve_ram_max_mb = $stats.resolve_ram_max
}
Save-Json $summary (Join-Path $Results 'podsumowanie.json')
Write-Header 'Pomiar zakonczony'
foreach ($k in $summary.Keys) { Write-Info ('{0,-26} {1}' -f $k, $summary[$k]) }
Protect-Results $Results
$zip = New-ResultsZip $Results "StudioFlow_Etap0_Monitor_$ts"
Write-Ok "Plik z wynikami: $zip"
Write-Info 'Wyslij ten plik razem z wynikami glownych testow.'
Start-Process explorer.exe "/select,`"$zip`""
