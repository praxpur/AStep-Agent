param([string]$NodeDir,[string]$RustBin,[string]$CargoHome,[string]$BuildTools = "D:/appdata/BuildTools")
$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if ($NodeDir) { $env:PATH = "$NodeDir;$env:PATH" }
if ($RustBin) { $env:PATH = "$RustBin;$env:PATH" }
if ($CargoHome) { $env:CARGO_HOME = $CargoHome }
# VS installation is reused; this process imports only compiler environment variables.
$VcVars = Join-Path $BuildTools "VC/Auxiliary/Build/vcvars64.bat"
if (Test-Path -LiteralPath $VcVars) { cmd /c "`"$VcVars`" >nul && set" | ForEach-Object { if ($_ -match '^([^=]+)=(.*)$') { [Environment]::SetEnvironmentVariable($matches[1],$matches[2],"Process") } } }
Set-Location -LiteralPath $Repo
& npm.cmd ci --ignore-scripts
if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
New-Item -ItemType Directory -Path "$Repo/artifacts" -Force | Out-Null
& cargo.exe metadata --manifest-path "$Repo/apps/desktop/src-tauri/Cargo.toml" --locked --format-version 1 --filter-platform x86_64-pc-windows-msvc | Set-Content -LiteralPath "$Repo/artifacts/cargo-metadata.json" -Encoding utf8
if ($LASTEXITCODE -ne 0) { throw "Cargo metadata failed" }
& "$PSScriptRoot/package-sidecar.ps1"
& npm.cmd run desktop -- build
if ($LASTEXITCODE -ne 0) { throw "Tauri build failed" }
