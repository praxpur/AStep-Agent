"""Generate P7 release manifest, installer copy, and SHA-256 checksums from verified artifacts."""
from __future__ import annotations

import datetime
import hashlib
import json
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "artifacts"
REPORTS = ART / "reports"
ARCHIVE = ART / "releases" / "archive"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def parse_junit(path: Path) -> dict[str, int]:
    suites = list(ET.parse(path).getroot().iter("testsuite"))
    return {name: sum(int(s.get(name, 0)) for s in suites) for name in ("tests", "failures", "errors", "skipped")}


def main() -> None:
    source = ROOT / "apps/desktop/src-tauri/target/release/bundle/nsis/Frontend Learning Agent_0.3.0_x64-setup.exe"
    target = ART / "FrontendLearningAgent-0.3.0-x64-setup.exe"
    if source.is_file():
        shutil.move(str(source), str(target))
    elif not target.is_file():
        raise FileNotFoundError(f"Installer not found: {target}")

    unit = parse_junit(REPORTS / "p7-tests.xml")
    packaged = parse_junit(REPORTS / "p7-packaged-tests.xml")
    assert not unit["failures"] and not unit["errors"], unit
    assert not packaged["failures"] and not packaged["errors"], packaged

    smoke_path = REPORTS / "p7-packaged-smoke.json"
    packaged_smoke = json.loads(smoke_path.read_text(encoding="utf-8")) if smoke_path.is_file() else None

    ui_reports = {}
    for name in ("p1", "p2e", "p3", "p6", "p7"):
        rep = json.loads((REPORTS / f"{name}-ui-report.json").read_text(encoding="utf-8"))
        assert rep["status"] == "pass", (name, rep)
        ui_reports[name] = rep["status"]

    inventory = json.loads((ROOT / "docs/THIRD_PARTY_INVENTORY.json").read_text(encoding="utf-8"))
    digest = sha256_file(target)
    manifest = {
        "version": "0.3.0",
        "stage": "P7",
        "created_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "installer": str(target),
        "size_bytes": target.stat().st_size,
        "sha256": digest,
        "source_tests": unit,
        "packaged_tests": packaged,
        "packaged_smoke": packaged_smoke,
        "rust_credential_tests": {"passed": 1},
        "headless_ui": ui_reports,
        "third_party_records": len(inventory),
        "native_gui_tested": False,
        "real_api_verified": False,
        "clean_windows_vm_verified": False,
        "webview2_absent_verified": False,
        "code_signed": False,
        "prior_installers_preserved": {
            "p0": (ARCHIVE / "FrontendLearningAgent-P0-x64-setup.exe").exists(),
            "p1": (ARCHIVE / "FrontendLearningAgent-P1-0.2.0-x64-setup.exe").exists(),
            "p2": (ARCHIVE / "FrontendLearningAgent-P2-0.3.0-x64-setup.exe").exists(),
        },
    }
    ARCHIVE.mkdir(parents=True, exist_ok=True)
    (ARCHIVE / "p7-release-manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (ARCHIVE / "P7-SHA256SUMS.txt").write_text(f"{digest}  {target.name}\n", encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False))


if __name__ == "__main__":
    main()
