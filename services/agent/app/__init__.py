"""Allow optional standalone classroom/backend modules when present."""
import os
from pathlib import Path

if os.environ.get("FLA_DISABLE_CLASSROOM", "").strip().lower() not in {"1", "true", "yes"}:
    _classroom_dir = os.environ.get("FLA_CLASSROOM_DIR", "").strip()
    _backend = (
        Path(_classroom_dir) / "backend"
        if _classroom_dir
        else Path(__file__).resolve().parents[3] / "classroom" / "backend"
    )
    if _backend.is_dir():
        _backend_str = str(_backend)
        if _backend_str not in __path__:
            __path__.append(_backend_str)
