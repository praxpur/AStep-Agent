"""Pytest session cleanup hooks to avoid leaving temp directories in %TEMP%."""
from __future__ import annotations

import gc
import shutil
import tempfile
from pathlib import Path


def pytest_unconfigure(config) -> None:
    """Remove session basetemp under the OS temp directory once tests finish."""
    tmp_factory = getattr(config, "_tmp_path_factory", None)
    basetemp = getattr(tmp_factory, "_basetemp", None) if tmp_factory is not None else None
    if basetemp is None:
        return
    base_path = Path(basetemp).resolve()
    sys_temp = Path(tempfile.gettempdir()).resolve()
    if base_path == sys_temp or sys_temp not in base_path.parents:
        return
    gc.collect()
    shutil.rmtree(base_path, ignore_errors=True)
    parent = base_path.parent
    if parent.name.startswith("pytest-of-") and parent.parent == sys_temp:
        try:
            if not any(parent.iterdir()):
                parent.rmdir()
        except OSError:
            pass
