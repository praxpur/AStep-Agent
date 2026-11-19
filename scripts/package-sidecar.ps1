param([string]$Python = (Join-Path $PSScriptRoot "../.venv/Scripts/python.exe"))
$ErrorActionPreference = "Stop"
$Repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Resources = Join-Path $Repo "apps/desktop/src-tauri/resources"
& $Python -m PyInstaller --noconfirm --clean --onedir --console --name fla-agent --paths "$Repo/services/agent" --collect-all langgraph --collect-all langchain_core --collect-all langgraph_checkpoint --copy-metadata langgraph --copy-metadata pydantic --copy-metadata playwright --copy-metadata html5lib --copy-metadata tinycss2 --copy-metadata esprima --distpath "$Repo/build/sidecar" --workpath "$Repo/build/pyinstaller" --specpath "$Repo/build" "$Repo/services/agent/main.py"
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }
if (Test-Path -LiteralPath "$Resources/agent") { Remove-Item -LiteralPath "$Resources/agent" -Recurse -Force }
New-Item -ItemType Directory -Path "$Resources/agent" -Force | Out-Null
Copy-Item -Path "$Repo/build/sidecar/fla-agent/*" -Destination "$Resources/agent" -Recurse -Force
if (Test-Path -LiteralPath "$Repo/courses/starters") {
  New-Item -ItemType Directory -Path "$Resources/agent/starters" -Force | Out-Null
  Copy-Item -Path "$Repo/courses/starters/*" -Destination "$Resources/agent/starters" -Recurse -Force
}
if (Test-Path -LiteralPath "$Repo/courses/frontend/package") {
  New-Item -ItemType Directory -Path "$Resources/agent/courses/frontend/package" -Force | Out-Null
  Copy-Item -Path "$Repo/courses/frontend/package/*" -Destination "$Resources/agent/courses/frontend/package" -Recurse -Force
}
# Full Chromium distribution, matching the pinned Playwright browser revision.
New-Item -ItemType Directory -Path "$Resources/browsers" -Force | Out-Null
Get-ChildItem -LiteralPath "$Repo/.tools/browsers" -Directory | Where-Object { $_.Name -like "chromium-*" -or $_.Name -like "ffmpeg-*" } | ForEach-Object { Copy-Item -LiteralPath $_.FullName -Destination "$Resources/browsers" -Recurse -Force }

& $Python "$Repo/scripts/collect-licenses.py"
if ($LASTEXITCODE -ne 0) { throw "License collection failed" }
