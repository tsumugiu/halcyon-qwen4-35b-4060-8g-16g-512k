<#
编译 halcyon 的 strata-poly 引擎（Windows / MSVC + CUDA + Ninja）。

  .\build-engine.ps1                          # 默认 sm_89（RTX 4060 等），CUDA 自动找
  .\build-engine.ps1 -Arch 86-real            # RTX 3060 Ti / 3070 / 3080 等
  .\build-engine.ps1 -Arch 120-real           # RTX 5060/5070/5080/5090（Blackwell）
  .\build-engine.ps1 -CudaRoot "C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v13.0" -Arch 120-real
  .\build-engine.ps1 -VsVars "D:\...\vcvars64.bat"

需要：Visual Studio 2022（MSVC v143）或 Build Tools、CUDA Toolkit（含 nvcc）、
      cmake + ninja（kit 的 venv 里装一份即可：python -m pip install cmake ninja）。
编译完把 build\strata-poly.exe 拷贝到 engine\strata-poly.exe（配置里的 exe 就指它）。
#>
param(
  [string]$Kit = '',
  [string]$Arch = '89-real',
  [string]$CudaRoot = '',
  [string]$VsVars = '',
  [string]$Cmake = '',
  [string]$Ninja = '',
  [switch]$NoCopy
)
$ErrorActionPreference = 'Stop'
# 本脚本在 deploy\qwen4-8g 下，仓库根是往上两级
if (-not $Kit) { $Kit = Split-Path -Parent (Split-Path -Parent $PSScriptRoot) }
$halcyon = $Kit
$engineSrc = Join-Path $halcyon 'engine'
if (-not (Test-Path -LiteralPath (Join-Path $engineSrc 'CMakeLists.txt'))) {
  throw "找不到 $engineSrc\CMakeLists.txt —— 先 git clone halcyon v0.2.0 到 $halcyon"
}
$buildDir = Join-Path $Kit 'build'
$runtime = Join-Path $Kit 'runtime'
New-Item -ItemType Directory -Force -Path $buildDir, $runtime | Out-Null

# --- vcvars64.bat
if (-not $VsVars) {
  $candidates = @(
    'C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat',
    'C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat',
    'C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvars64.bat',
    'C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvars64.bat',
    'C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat',
    'C:\Program Files (x86)\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat'
  )
  $VsVars = $candidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
  if (-not $VsVars) { throw "找不到 vcvars64.bat，用 -VsVars 指定（要安装 Visual Studio 2022 的 MSVC 生成工具）" }
}
if (-not (Test-Path -LiteralPath $VsVars)) { throw "vcvars64.bat 不存在：$VsVars" }

# --- nvcc
if (-not $CudaRoot) {
  $cudaCandidates = @()
  $cudaCandidates += (Get-ChildItem 'C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA' -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending | ForEach-Object { $_.FullName })
  $nc = Get-Command nvcc.exe -ErrorAction SilentlyContinue
  if ($nc) { $cudaCandidates += (Split-Path -Parent (Split-Path -Parent $nc.Source)) }
  $CudaRoot = $cudaCandidates | Where-Object { Test-Path -LiteralPath (Join-Path $_ 'bin\nvcc.exe') } | Select-Object -First 1
  if (-not $CudaRoot) { throw "找不到 CUDA（nvcc.exe），用 -CudaRoot 指定，例如 `"C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.9`"" }
}
$nvcc = Join-Path $CudaRoot 'bin\nvcc.exe'
if (-not (Test-Path -LiteralPath $nvcc)) { throw "nvcc 不存在：$nvcc" }

# --- cmake / ninja：先找 venv 里的，再找 PATH
$venvScripts = Join-Path $halcyon 'terminal\.venv\Scripts'
if (-not $Cmake) {
  $p = Join-Path $venvScripts 'cmake.exe'
  if (Test-Path -LiteralPath $p) { $Cmake = $p } else { $c = Get-Command cmake -ErrorAction SilentlyContinue; if ($c) { $Cmake = $c.Source } }
}
if (-not $Ninja) {
  $p = Join-Path $venvScripts 'ninja.exe'
  if (Test-Path -LiteralPath $p) { $Ninja = $p } else { $n = Get-Command ninja -ErrorAction SilentlyContinue; if ($n) { $Ninja = $n.Source } }
}
if (-not $Cmake -or -not $Ninja) {
  throw "缺 cmake 或 ninja。在 kit 的 venv 里装：`"$venvScripts\python.exe`" -m pip install cmake ninja`n或自己装好放到 PATH 上，再用 -Cmake / -Ninja 指定。"
}

$cmdFile = Join-Path $runtime 'build.cmd'
$logFile = Join-Path $runtime 'build.log'
$lines = @(
  '@echo off',
  ('call "' + $VsVars + '" >nul'),
  ('"' + $Cmake + '" -G Ninja -S "' + $engineSrc + '" -B "' + $buildDir + '" ' +
   '-DCMAKE_BUILD_TYPE=Release -DCMAKE_CUDA_ARCHITECTURES=' + $Arch + ' ' +
   '-DSTRATA_BUILD_POLY=ON -DSTRATA_ENABLE_CUDA=ON -DSTRATA_BUILD_TESTS=OFF ' +
   '-DCMAKE_CUDA_COMPILER="' + ($nvcc -replace '\\', '/') + '" ' +
   '-DCMAKE_MAKE_PROGRAM="' + ($Ninja -replace '\\', '/') + '"'),
  'if errorlevel 1 exit /b 1',
  ('"' + $Ninja + '" -C "' + $buildDir + '" strata-poly'),
  'if errorlevel 1 exit /b 2',
  'exit /b 0'
)
Set-Content -LiteralPath $cmdFile -Value $lines -Encoding ASCII
"configure + build (arch=$Arch):"
Get-Content -LiteralPath $cmdFile
& cmd.exe /c "`"$cmdFile`"" 2>&1 | Tee-Object -FilePath $logFile | Out-Host
if ($LASTEXITCODE -ne 0) { throw "编译失败（exit $LASTEXITCODE），日志：$logFile" }

$built = Join-Path $buildDir 'strata-poly.exe'
if (-not (Test-Path -LiteralPath $built)) { throw "编译似乎成功但找不到 $built" }
if (-not $NoCopy) {
  $destDir = Join-Path $Kit 'terminal\engine-poly'
  New-Item -ItemType Directory -Force -Path $destDir | Out-Null
  $dest = Join-Path $destDir 'strata-poly.exe'
  Copy-Item -LiteralPath $built -Destination $dest -Force
  "copied → $dest  ($([math]::Round((Get-Item -LiteralPath $dest).Length / 1MB, 1)) MB)"
}
"done. 下一步: powershell -ExecutionPolicy Bypass -File .\start.ps1 -Profile iq2"
