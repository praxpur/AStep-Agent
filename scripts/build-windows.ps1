param(
  [string]$NodeDir,
  [string]$RustBin,
  [string]$RustupHome,
  [string]$CargoHome,
  [string]$BuildTools = "D:/appdata/BuildTools"
)
$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not $CargoHome -and (Test-Path -LiteralPath "$Repo/.tools/cargo")) {
  $CargoHome = "$Repo/.tools/cargo"
}
$ReadestTools = "D:/Codes/Projects/readest/.build-tools"
$ReadestStableBin = "$ReadestTools/rustup/toolchains/stable-x86_64-pc-windows-msvc/bin"
$rustcCmd = Get-Command rustc.exe -ErrorAction SilentlyContinue
$rustcOk = $false
if ($rustcCmd) {
  Push-Location -LiteralPath $Repo
  try {
    & $rustcCmd.Source -V *> $null
    if ($LASTEXITCODE -eq 0) { $rustcOk = $true }
  } catch {} finally { Pop-Location }
}
if (-not $RustupHome -and -not $rustcOk -and (Test-Path -LiteralPath "$ReadestTools/rustup")) {
  $RustupHome = "$ReadestTools/rustup"
}
if (-not $RustBin -and -not $rustcOk) {
  if (Test-Path -LiteralPath "$ReadestStableBin/rustc.exe") {
    $RustBin = "$ReadestStableBin;$ReadestTools/cargo/bin"
  } elseif (Test-Path -LiteralPath "$ReadestTools/cargo/bin/cargo.exe") {
    $RustBin = "$ReadestTools/cargo/bin"
  }
}
if (-not $NodeDir -and -not (Get-Command npm.cmd -ErrorAction SilentlyContinue) -and (Test-Path -LiteralPath "$ReadestTools/node-v24.22.1-win-x64")) {
  $NodeDir = "$ReadestTools/node-v24.22.1-win-x64"
}
if ($NodeDir) { $env:PATH = "$NodeDir;$env:PATH" }
if ($RustBin) { $env:PATH = "$RustBin;$env:PATH" }
if ($RustupHome) {
  $env:RUSTUP_HOME = $RustupHome
  if (($RustupHome -eq "$ReadestTools/rustup") -and -not $env:RUSTUP_TOOLCHAIN -and (Test-Path -LiteralPath "$ReadestStableBin/rustc.exe")) {
    $env:RUSTUP_TOOLCHAIN = "stable-x86_64-pc-windows-msvc"
  }
}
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
