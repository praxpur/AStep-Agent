param([string]$BuildTools = $env:VS_BUILDTOOLS)

$ErrorActionPreference = "Stop"
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $repo ".venv/Scripts/python.exe"
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) {
  throw "Missing $python. Run 'uv sync --frozen' first."
}
if (-not (Test-Path -LiteralPath (Join-Path $repo "node_modules/@tauri-apps/cli") -PathType Container)) {
  throw "Missing desktop dependencies. Run 'npm.cmd ci --ignore-scripts' first."
}

$userCargo = if ($env:USERPROFILE) { Join-Path $env:USERPROFILE ".cargo/bin" } else { "" }
if ($BuildTools) {
  $rustRoot = Join-Path $BuildTools "Rust"
  $rustBin = Join-Path $rustRoot "cargo/bin"
  $rustup = Join-Path $rustRoot "rustup"
  $stable = "stable-x86_64-pc-windows-msvc"
  if (-not (Get-Command cargo.exe -ErrorAction SilentlyContinue) -and (Test-Path -LiteralPath (Join-Path $rustBin "cargo.exe"))) {
    $env:PATH = "$rustBin;$env:PATH"
    if (-not $env:RUSTUP_HOME) { $env:RUSTUP_HOME = $rustup }
    if (-not $env:RUSTUP_TOOLCHAIN -and (Test-Path -LiteralPath (Join-Path $rustup "toolchains/$stable/bin/rustc.exe"))) {
      $env:RUSTUP_TOOLCHAIN = $stable
    }
  }
}
if (-not (Get-Command cargo.exe -ErrorAction SilentlyContinue) -and $userCargo -and (Test-Path -LiteralPath (Join-Path $userCargo "cargo.exe"))) {
  $env:PATH = "$userCargo;$env:PATH"
}
if (-not (Get-Command cargo.exe -ErrorAction SilentlyContinue)) {
  throw "Cargo is unavailable. Install the project's Rust MSVC toolchain or supply -BuildTools."
}
$cargoCache = Join-Path $repo ".tools/cargo"
if (-not $env:CARGO_HOME -and (Test-Path -LiteralPath (Join-Path $cargoCache "registry"))) {
  $env:CARGO_HOME = $cargoCache
}

$vcvars = if ($BuildTools) { Join-Path $BuildTools "VC/Auxiliary/Build/vcvars64.bat" } else { "C:/BuildTools/VC/Auxiliary/Build/vcvars64.bat" }
if (-not (Test-Path -LiteralPath $vcvars)) { $vcvars = "C:/BuildTools/VC/Auxiliary/Build/vcvars64.bat" }
if (Test-Path -LiteralPath $vcvars -PathType Leaf) {
  cmd.exe /c ('"{0}" >nul && set' -f $vcvars) | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') {
      [Environment]::SetEnvironmentVariable($matches[1], $matches[2], "Process")
    }
  }
  if ($LASTEXITCODE -ne 0) { throw "Could not initialize the Visual C++ build environment." }
}

Set-Location -LiteralPath $repo
$config = Join-Path $repo "apps/desktop/src-tauri/tauri.dev.conf.json"
npm.cmd run desktop -- dev --config "$config"
exit $LASTEXITCODE

