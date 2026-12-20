param(
  [string]$NodeDir,
  [string]$RustBin,
  [string]$RustupHome,
  [string]$CargoHome,
  [string]$BuildTools = $env:VS_BUILDTOOLS
)
$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not $CargoHome -and (Test-Path -LiteralPath "$Repo/.tools/cargo")) {
  $CargoHome = "$Repo/.tools/cargo"
}
if ($NodeDir) { $env:PATH = "$NodeDir;$env:PATH" }
if ($RustBin) { $env:PATH = "$RustBin;$env:PATH" }
if ($RustupHome) { $env:RUSTUP_HOME = $RustupHome }
if ($CargoHome) { $env:CARGO_HOME = $CargoHome }
# VS installation is reused; this process imports only compiler environment variables.
if ($BuildTools) {
  $VcVars = Join-Path $BuildTools "VC/Auxiliary/Build/vcvars64.bat"
  if (Test-Path -LiteralPath $VcVars) { cmd /c "`"$VcVars`" >nul && set" | ForEach-Object { if ($_ -match '^([^=]+)=(.*)$') { [Environment]::SetEnvironmentVariable($matches[1],$matches[2],"Process") } } }
}
Set-Location -LiteralPath $Repo
& npm.cmd ci --ignore-scripts
if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
New-Item -ItemType Directory -Path "$Repo/artifacts" -Force | Out-Null
& cargo.exe metadata --manifest-path "$Repo/apps/desktop/src-tauri/Cargo.toml" --locked --format-version 1 --filter-platform x86_64-pc-windows-msvc | Set-Content -LiteralPath "$Repo/artifacts/cargo-metadata.json" -Encoding utf8
if ($LASTEXITCODE -ne 0) { throw "Cargo metadata failed" }
& "$PSScriptRoot/package-sidecar.ps1"
if (Test-Path -LiteralPath "$Repo/build") { Remove-Item -LiteralPath "$Repo/build" -Recurse -Force }
& npm.cmd run desktop -- build
if ($LASTEXITCODE -ne 0) { throw "Tauri build failed" }

$Pkg = Get-Content -LiteralPath "$Repo/package.json" -Raw | ConvertFrom-Json
$Version = $Pkg.version
$BundleNsis = "$Repo/apps/desktop/src-tauri/target/release/bundle/nsis/Frontend Learning Agent_${Version}_x64-setup.exe"
$UnifiedInstaller = "$Repo/artifacts/FrontendLearningAgent-${Version}-x64-setup.exe"
if (-not (Test-Path -LiteralPath $BundleNsis)) { throw "Expected NSIS installer not found: $BundleNsis" }
Move-Item -LiteralPath $BundleNsis -Destination $UnifiedInstaller -Force
$Hash = (Get-FileHash -LiteralPath $UnifiedInstaller -Algorithm SHA256).Hash.ToLower()
"$Hash  FrontendLearningAgent-${Version}-x64-setup.exe" | Set-Content -LiteralPath "$Repo/artifacts/SHA256SUMS.txt" -Encoding utf8
Write-Host "Unified installer: $UnifiedInstaller (SHA256: $Hash)"
