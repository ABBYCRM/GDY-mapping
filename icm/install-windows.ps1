# Install ICM (https://github.com/rtk-ai/icm) on Windows x64, the way GDY-mapping uses it.
#   powershell -ExecutionPolicy Bypass -File icm\install-windows.ps1 [-Version icm-v0.11.6]
# Downloads the release zip, verifies its SHA-256 against the release's checksums.txt, installs icm.exe to
# %LOCALAPPDATA%\icm\bin, adds that folder to the user PATH, writes config.toml (only if none exists) and
# runs `icm.exe init --mode cli` (adds an ICM block to the instruction files of the AI tools it detects).
param([string]$Version = 'icm-v0.11.6')
$ErrorActionPreference = 'Stop'
$asset = 'icm-x86_64-pc-windows-msvc.zip'
$base = "https://github.com/rtk-ai/icm/releases/download/$Version"
$tmp = Join-Path $env:TEMP "icm-install-$Version"
New-Item -ItemType Directory -Force $tmp | Out-Null
Invoke-WebRequest "$base/$asset" -OutFile "$tmp\$asset" -UseBasicParsing
Invoke-WebRequest "$base/checksums.txt" -OutFile "$tmp\checksums.txt" -UseBasicParsing
$want = ((Get-Content "$tmp\checksums.txt" | Select-String $asset).Line -split '\s+')[0].ToLower()
$got = (Get-FileHash "$tmp\$asset" -Algorithm SHA256).Hash.ToLower()
if (-not $want -or $want -ne $got) { throw "Checksum mismatch for $asset (want $want, got $got). Nothing installed." }
Expand-Archive "$tmp\$asset" -DestinationPath "$tmp\x" -Force
$bin = Join-Path $env:LOCALAPPDATA 'icm\bin'
New-Item -ItemType Directory -Force $bin | Out-Null
Copy-Item (Get-ChildItem "$tmp\x" -Recurse -Filter icm.exe | Select-Object -First 1).FullName "$bin\icm.exe" -Force
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (($userPath -split ';') -notcontains $bin) { [Environment]::SetEnvironmentVariable('Path', ($userPath.TrimEnd(';') + ';' + $bin), 'User') }
[Environment]::SetEnvironmentVariable('ICM_NO_EMBEDDINGS', '1', 'User'); $env:ICM_NO_EMBEDDINGS = '1'
$cfgDir = Join-Path $env:APPDATA 'icm\icm\config'
New-Item -ItemType Directory -Force $cfgDir | Out-Null
if (-not (Test-Path "$cfgDir\config.toml")) { Copy-Item (Join-Path $PSScriptRoot 'config.toml') "$cfgDir\config.toml" }
& "$bin\icm.exe" --version
& "$bin\icm.exe" init --mode cli
Write-Host "Done. Open a new terminal. In PowerShell always type icm.exe (plain 'icm' is Invoke-Command)."
