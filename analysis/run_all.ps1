# 一键重算（相对工作树；不写外部生产/E）：市场效应 → 面板 → 事件研究 → 敏感性 → 曲线 → 市场公开投影 → 报告
# 用法：pwsh -File <repo>/analysis/run_all.ps1
# 旧版声学计算不再进入公开流水线；历史原件保留在 analysis/legacy/ 并标 legacy_withdrawn。
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$env:PYTHONIOENCODING = 'utf-8'

$root = $PSScriptRoot
$repo = Split-Path -Parent $root
$env:MPLCONFIGDIR = Join-Path $root '.mplcache'
$env:PYTHONDONTWRITEBYTECODE = '1'
if ($env:WX409_ANALYSIS_PY -and (Test-Path -LiteralPath $env:WX409_ANALYSIS_PY)) {
    $py = $env:WX409_ANALYSIS_PY
} else {
    $py = Join-Path $root '.venv\Scripts\python.exe'
    if (-not (Test-Path -LiteralPath $py)) {
        $cmd = Get-Command python -ErrorAction Stop
        $py = $cmd.Source
    }
}
$out = Join-Path $root 'out'
$dash = Join-Path $repo 'dashboard'

$steps = @(
    'build.py',
    'build_panel_raw.py',
    'stats_did.py',
    'stats_sensitivity.py',
    'curve_did.py',
    'make_assets.py',
    'render_claims.py'
)

$sw = [Diagnostics.Stopwatch]::StartNew()
foreach ($s in $steps) {
    Write-Host "== $s" -ForegroundColor Cyan
    & $py -B -X utf8 (Join-Path $root $s)
    if ($LASTEXITCODE -ne 0) { throw "$s 失败（exit $LASTEXITCODE）" }
}

# 只发布市场公开投影：stats-v2.json + analysis-v2.html；不再复制/生成公开的旧声学 JSON
Copy-Item -LiteralPath (Join-Path $out 'stats-v2.json') -Destination (Join-Path $dash 'stats-v2.json') -Force
Copy-Item -LiteralPath (Join-Path $root 'page_template.html') -Destination (Join-Path $dash 'analysis-v2.html') -Force
# 旧撤回声学 URL 只保留严格 stub（短状态/版本/hash，无历史数据），每次重跑都覆盖任何旧文件。
Copy-Item -LiteralPath (Join-Path $root 'vocal_claims_withdrawn_stub.json') -Destination (Join-Path $dash 'vocal_claims.json') -Force
$sw.Stop()
Write-Host ("完成，用时 {0:N1}s → dashboard\stats-v2.json + dashboard\analysis-v2.html（仅市场效应与口径敏感性）" -f $sw.Elapsed.TotalSeconds) -ForegroundColor Green
