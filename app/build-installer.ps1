# build-installer.ps1 -- 先打包 exe，再生成安装器；可选签名。
# 用法:
#   powershell -NoProfile -File app\build-installer.ps1
#   powershell -NoProfile -File app\build-installer.ps1 -CertificateThumbprint <thumbprint>
param(
  [string] $CertificateThumbprint
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Push-Location $root
try {
  # 1. exe
  Get-Process claimforge-studio -ErrorAction SilentlyContinue | Stop-Process -Force
  Start-Sleep -Milliseconds 500
  Remove-Item 'dist\claimforge-studio.exe' -Force -ErrorAction SilentlyContinue
  & .\.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check pyinstaller
  & .\.venv\Scripts\pyinstaller.exe `
      --noconfirm --onefile --windowed --name claimforge-studio `
      --paths . --collect-submodules claimforge `
      --add-data "eval/cases.json;eval" --icon app\icon.ico `
      --version-file app\version_info.txt `
      app\studio.py
  if ($LASTEXITCODE -ne 0) { throw "pyinstaller exit $LASTEXITCODE" }

  # 2. installer
  $iscc = @(
    "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
  ) | Where-Object { Test-Path $_ } | Select-Object -First 1
  if (-not $iscc) { throw 'Inno Setup not found: winget install JRSoftware.InnoSetup' }
  & $iscc 'app\installer.iss' | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "ISCC exit $LASTEXITCODE" }

  # 3. optional signing (needs a real code-signing certificate)
  $targets = @('dist\claimforge-studio.exe', 'dist\claimforge-studio-1.3.0-setup.exe')
  if ($CertificateThumbprint) {
    $cert = Get-ChildItem "Cert:\CurrentUser\My\$CertificateThumbprint" -ErrorAction Stop
    foreach ($target in $targets) {
      $sig = Set-AuthenticodeSignature -FilePath $target -Certificate $cert `
              -TimestampServer 'http://timestamp.digicert.com' -ErrorAction Continue
      Write-Host ("signed {0}: {1}" -f $target, $sig.Status)
    }
  } else {
    Write-Host 'unsigned (no -CertificateThumbprint given)'
  }

  foreach ($target in $targets) {
    if (Test-Path $target) {
      Write-Host ("{0}  {1:N1} MB" -f $target, ((Get-Item $target).Length / 1MB))
    }
  }
} finally {
  Pop-Location
}
