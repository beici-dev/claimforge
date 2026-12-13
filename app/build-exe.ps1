# build-exe.ps1 -- 打包成独立的 windowed 可执行文件（不依赖本机 Python）
# 用法: powershell -NoProfile -ExecutionPolicy Bypass -File app\build-exe.ps1
param()
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Push-Location $root
try {
  if (-not (Test-Path '.venv\Scripts\python.exe')) {
    throw '缺少 .venv：先运行 py -3.11 -m venv .venv 并安装依赖'
  }
  & .\.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check pyinstaller
  & .\.venv\Scripts\pyinstaller.exe `
      --noconfirm --clean --onefile --windowed `
      --name claimforge-studio `
      --paths . --collect-submodules claimforge `
      --add-data "eval/cases.json;eval" --icon app\icon.ico `
      --version-file app\version_info.txt `
      app\studio.py
  if ($LASTEXITCODE -ne 0) { throw "pyinstaller exit $LASTEXITCODE" }
  $exe = Join-Path $root 'dist\claimforge-studio.exe'
  $size = (Get-Item $exe).Length / 1MB
  Write-Host ("built {0} ({1:N1} MB)" -f $exe, $size)
} finally {
  Pop-Location
}
