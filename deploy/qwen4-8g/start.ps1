<#
启动（或重启）Qwen4-35B-A3B 的 serve + 引擎。

  .\start.ps1                      # 默认 iq2，端口 8083
  .\start.ps1 -Profile iq3
  .\start.ps1 -Port 8084 -NoWait
  .\start.ps1 -Stop                # 只停掉监听该端口的服务 + strata-poly 进程

前置：python prepare.py --profile <iq2|iq3>   （权重、tokenizer、config 都就绪）
      build-engine.ps1                        （engine\strata-poly.exe 在）
#>
param(
  [ValidateSet('iq2', 'iq3')] [string]$Profile = 'iq2',
  [int]$Port = 8083,
  [string]$ApiKey = 'sk-local-qwen4',
  [string]$Kit = '',
  [switch]$NoWait,
  [switch]$Stop
)
$ErrorActionPreference = 'Stop'
# 本脚本在 deploy\qwen4-8g 下，仓库根是往上两级
if (-not $Kit) { $Kit = Split-Path -Parent (Split-Path -Parent $PSScriptRoot) }
$terminal = Join-Path $Kit 'terminal'
$py = Join-Path $terminal '.venv\Scripts\python.exe'
$cfg = Join-Path $Kit "config\strata-qwen4-8g-$Profile.json"
$exe = Join-Path $Kit 'terminal\engine-poly\strata-poly.exe'

function Stop-Ours {
  try {
    $conns = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
      try { Stop-Process -Id $c.OwningProcess -Force -ErrorAction SilentlyContinue } catch {}
    }
  } catch {}
  # 只杀本 kit 的引擎进程（按命令行里的 exe 路径认），不碰别的实例
  $exeNorm = ((Join-Path $Kit 'terminal\engine-poly\strata-poly.exe') -replace '\\', '/')
  Get-CimInstance Win32_Process -Filter "Name='strata-poly.exe'" -ErrorAction SilentlyContinue | ForEach-Object {
    $cl = $_.CommandLine
    if ($cl -and (($cl -replace '\\', '/') -like "*$exeNorm*")) {
      try { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } catch {}
    }
  }
}

Stop-Ours
if ($Stop) { "stopped (port $Port)"; return }
Start-Sleep -Seconds 3

if (-not (Test-Path -LiteralPath $py)) {
  throw "找不到 venv 的 python：$py`n先装依赖（README 第 2 步）：cd halcyon\terminal; python -m venv .venv; .venv\Scripts\python.exe -m pip install -r requirements.txt"
}
if (-not (Test-Path -LiteralPath $cfg)) {
  throw "找不到配置 $cfg —— 先运行：python deploy\qwen4-8g\prepare.py --profile $Profile"
}
if (-not (Test-Path -LiteralPath $exe)) {
  throw "找不到引擎 $exe —— 先运行：powershell -ExecutionPolicy Bypass -File .\build-engine.ps1"
}

$runtime = Join-Path $Kit 'runtime'
New-Item -ItemType Directory -Force -Path $runtime | Out-Null
$out = Join-Path $runtime 'serve.out.log'
$err = Join-Path $runtime 'serve.err.log'
Remove-Item -LiteralPath $out, $err -ErrorAction SilentlyContinue

$env:PYTHONPATH = $terminal
$env:STRATA_API_KEY = $ApiKey

$argList = @(
  '-u', '-m', 'serve.server',
  '--engine', 'strata',
  '--config', ('"' + $cfg + '"'),
  '--host', '127.0.0.1',
  '--port', "$Port",
  '--api-key', $ApiKey
)
"starting: $py -m serve.server --config $cfg  (port $Port, profile $Profile)"
$p = Start-Process -FilePath $py -ArgumentList $argList -WorkingDirectory $terminal `
  -RedirectStandardOutput $out -RedirectStandardError $err -WindowStyle Hidden -PassThru

if ($NoWait) { "started pid=$($p.Id); log: $out"; return }

$ready = $false
for ($i = 0; $i -lt 180; $i++) {
  Start-Sleep -Seconds 2
  try {
    $m = Invoke-RestMethod "http://127.0.0.1:$Port/v1/models" -TimeoutSec 2 -Headers @{ Authorization = "Bearer $ApiKey" }
    if ($m.data) { $ready = $true; break }
  } catch {}
  if ($p.HasExited -and $i -gt 5) { break }
}

if ($ready) {
  $ids = ($m.data | ForEach-Object { $_.id }) -join ', '
  "ready at $(Get-Date -Format s)  models: $ids"
  # warm_start: 重启后 warm 线程会把上次的前缀读回并 pin 住；这期间发请求会打断它
  $warm = Get-ChildItem -LiteralPath $runtime -Filter '*.warm-start' -ErrorAction SilentlyContinue
  if ($warm) {
    for ($i = 0; $i -lt 30; $i++) {
      if (Select-String -LiteralPath $out -Pattern 'warm start:.*(pinned from|stopped for a request)' -ErrorAction SilentlyContinue) { break }
      Start-Sleep -Seconds 1
    }
  }
  $payload = '{"model":"' + ($m.data[0].id) + '","messages":[{"role":"user","content":"Reply with the single word OK."}],"max_tokens":8,"temperature":0,"reasoning_effort":"none"}'
  try {
    $r = Invoke-RestMethod "http://127.0.0.1:$Port/v1/chat/completions" -Method Post -ContentType 'application/json' `
      -Headers @{ Authorization = "Bearer $ApiKey" } -Body $payload -TimeoutSec 600
    "chat ok, completion_tokens=$($r.usage.completion_tokens)"
  } catch {
    "chat ERROR: $($_.Exception.Message)"
  }
  "endpoint: http://127.0.0.1:$Port/v1  (api key: $ApiKey)"
  "logs: $out , $err"
} else {
  "NOT ready. 看日志:"
  if (Test-Path -LiteralPath $err) { Get-Content -LiteralPath $err -Tail 25 }
  if (Test-Path -LiteralPath $out) { Get-Content -LiteralPath $out -Tail 25 }
}
