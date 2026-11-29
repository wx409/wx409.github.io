# run_overnight_quality.ps1 -- night pipeline (ASCII only for PS 5.1 compatibility)
# Steps: wait S tier -> B tier -> studio -> transcribe studio clips -> summary -> reports
$ErrorActionPreference = 'Continue'
$root = 'D:\wx409.github.io'
$py = 'C:\Users\yezhe\AppData\Local\Programs\Python\Python310\python.exe'
$temp = Join-Path $root 'temp'
$log = Join-Path $temp 'overnight_quality.log'
$lock = Join-Path $temp 'overnight_quality.lock'
$doneMark = Join-Path $temp 'overnight_quality.DONE'
$env:HF_HUB_OFFLINE = '1'
$env:PYTHONIOENCODING = 'utf-8'
New-Item -ItemType Directory -Force -Path $temp | Out-Null

function Log($m) {
    $line = "[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $m
    Add-Content -Path $log -Value $line -Encoding UTF8
}

if (Test-Path $lock) {
    $oldPid = (Get-Content $lock -ErrorAction SilentlyContinue | Select-Object -First 1)
    if ($oldPid -and (Get-Process -Id $oldPid -ErrorAction SilentlyContinue)) {
        Log "another instance running PID=$oldPid, exit"
        exit 0
    }
}
Set-Content -Path $lock -Value $PID -Encoding UTF8
Log "=== night quality pipeline start PID=$PID ==="

function Wait-NoBatch {
    $waited = 0
    while ($true) {
        $running = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
            Where-Object { $_.CommandLine -match 'audio_baseline_batch|studio_baseline_batch' }
        if (-not $running) { return }
        Start-Sleep -Seconds 60
        $waited += 60
        if ($waited % 900 -eq 0) {
            $s = (Get-Content (Join-Path $root 'data\quality_batch_done.jsonl') -ErrorAction SilentlyContinue).Count
            $st = (Get-Content (Join-Path $root 'data\quality_studio_done.jsonl') -ErrorAction SilentlyContinue).Count
            Log "waiting: live=$s studio=$st elapsed_min=$([math]::Round($waited/60))"
        }
        if ($waited -gt 43200) { Log "wait timeout 12h"; return }
    }
}

$runningBatch = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -match 'audio_baseline_batch' }
if (-not $runningBatch) {
    $sDone = (Get-Content (Join-Path $root 'data\quality_batch_done.jsonl') -ErrorAction SilentlyContinue).Count
    if ($sDone -lt 900) {
        Log "start live S batch"
        & $py -X utf8 (Join-Path $root 'project_b\audio_baseline_batch.py') --limit 0 --tiers S *>> $log
    }
}
Wait-NoBatch
Log "live S done"

Log "start live B batch"
& $py -X utf8 (Join-Path $root 'project_b\audio_baseline_batch.py') --limit 0 --tiers B *>> $log
Wait-NoBatch
Log "live B done"

Log "start studio batch"
& $py -X utf8 (Join-Path $root 'project_b\studio_baseline_batch.py') --limit 0 *>> $log
Wait-NoBatch
Log "studio done"

Log "transcribe studio clips"
$studioFiles = Get-ChildItem 'E:\wx\王晰巡演_最优音频' -Recurse -File -Filter '*微博工作室*' -ErrorAction SilentlyContinue
foreach ($f in $studioFiles) {
    $tour = Split-Path (Split-Path (Split-Path $f.FullName -Parent) -Parent) -Leaf
    $out = Join-Path 'E:\wx\论文素材_王晰作传\现场talk' $tour
    & $py -X utf8 (Join-Path $root 'project_b\转写talk批次.py') --files $f.FullName --out $out *>> $log
}
Log "transcribe done"

Log "summary"
& $py -X utf8 (Join-Path $root 'project_b\quality_summary.py') *>> $log
Log "refresh reports"
& $py -X utf8 (Join-Path $root 'project_b\refresh_reports.py') *>> $log
& $py -X utf8 (Join-Path $root 'project_b\update_readme.py') *>> $log

$s = (Get-Content (Join-Path $root 'data\quality_batch_done.jsonl') -ErrorAction SilentlyContinue).Count
$st = (Get-Content (Join-Path $root 'data\quality_studio_done.jsonl') -ErrorAction SilentlyContinue).Count
Log "=== ALL DONE live=$s studio=$st ==="
New-Item -ItemType File -Force -Path $doneMark | Out-Null
Remove-Item $lock -Force -ErrorAction SilentlyContinue
