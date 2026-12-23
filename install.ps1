# install.ps1 —— fenix-obsidian Windows 安装器（与 install.sh 等价，幂等）。
# 用法：powershell -ExecutionPolicy Bypass -File install.ps1
# 依赖：py -3（Python ≥ 3.10）、git（可选）。

$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$LocalBin = Join-Path $env:USERPROFILE ".local\bin"
$ConfigDir = Join-Path $env:USERPROFILE ".config\fenix-obsidian"

function Info($msg) { Write-Host "==> $msg" }
function Warn($msg) { Write-Warning $msg }

# ── Python ≥ 3.10 ──────────────────────────────────────────────────
Info "检查 py -3（Python >= 3.10）"
$py = Get-Command "py" -ErrorAction SilentlyContinue
if (-not $py) { Warn "py 启动器不可用：请安装 Python >= 3.10"; exit 1 }
$ver = & py -3 -c "import sys; print('%d.%d' % (sys.version_info.major, sys.version_info.minor))"
$parts = $ver.Split(".")
if ([int]$parts[0] -lt 3 -or ([int]$parts[0] -eq 3 -and [int]$parts[1] -lt 10)) {
  Warn "需要 Python >= 3.10，当前 $ver"; exit 1
}
Write-Host "python $ver OK"

# ── venv 与依赖（幂等）────────────────────────────────────────────
$VenvDir = Join-Path $RepoRoot ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
  Info "创建 .venv"
  & py -3 -m venv $VenvDir
} else {
  Write-Host ".venv 已存在，跳过创建"
}
$DepsMarker = Join-Path $VenvDir ".fob-deps-ok"
if (Test-Path $DepsMarker) {
  Info "依赖已安装，跳过 pip install"
} else {
  Info "pip install -r requirements.txt"
  & $VenvPython -m pip install -q -r (Join-Path $RepoRoot "requirements.txt")
  New-Item -ItemType File -Path $DepsMarker -Force | Out-Null
}

# ── fob 启动器（fob.cmd）──────────────────────────────────────────
Info "写入 $LocalBin\fob.cmd"
New-Item -ItemType Directory -Force -Path $LocalBin | Out-Null
$FobCmd = Join-Path $LocalBin "fob.cmd"
$FobCmdContent = @"
@echo off
set "PYEXE=$VenvPython"
if not exist "%PYEXE%" set "PYEXE=py -3"
set "PYTHONPATH=$RepoRoot;%PYTHONPATH%"
%PYEXE% -m fob %*
"@
$Existing = $null
if (Test-Path $FobCmd) { $Existing = (Get-Item $FobCmd).Target }
# junction/复制场景：直接比较内容，一致则跳过
$NeedWrite = $true
if (Test-Path $FobCmd) {
  $Cur = (Get-Content $FobCmd -Raw -ErrorAction SilentlyContinue)
  $NeedWrite = ($Cur -ne $FobCmdContent)
}
if ($NeedWrite) { Set-Content -Path $FobCmd -Value $FobCmdContent -Encoding ASCII } else { Write-Host "fob.cmd 已一致，跳过" }

# ── Skill junction（真身在仓库，pull 即更新）──────────────────────
function Install-SkillJunction($Parent) {
  New-Item -ItemType Directory -Force -Path $Parent | Out-Null
  $Dest = Join-Path $Parent "fenix-obsidian"
  $Src = Join-Path $RepoRoot "skills\fenix-obsidian"
  if (Test-Path $Dest) {
    $item = Get-Item $Dest -Force
    if ($item.LinkType -eq "Junction" -and $item.Target -eq $Src) {
      Write-Host "skill 已安装：$Dest"
    } else {
      Warn "$Dest 已存在且不是指向本仓库的 junction；按约定不覆盖，请人工处理"
    }
  } else {
    New-Item -ItemType Junction -Path $Dest -Target $Src | Out-Null
    Write-Host "已安装 skill junction：$Dest"
  }
}
Install-SkillJunction (Join-Path $env:USERPROFILE ".agents\skills")
Install-SkillJunction (Join-Path $env:USERPROFILE ".claude\skills")

# ── 末尾状态（不影响安装退出码）──────────────────────────────────
Info "fob status"
try {
  & $FobCmd status --text
} catch {
  Warn "fob status 不可用属正常（尚未配置盘 / 远端）"
}
Info "安装完成。"
exit 0
