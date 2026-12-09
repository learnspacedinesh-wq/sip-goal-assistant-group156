"""Central configuration for the SIP Goal Planning Assistant.

All tunable values are read from environment variables (or a local .env file)
so that experiments are reproducible: the same .env gives the same behaviour.
See .env.example for the full list.
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"


def _load_dotenv(path: Path) -> None:
    """Tiny .env loader (avoids an extra dependency). Existing env vars win."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


_load_dotenv(ROOT_DIR / ".env")

RUNTIME_DIR = Path(os.getenv("SIP_RUNTIME_DIR") or "runtime")
if not RUNTIME_DIR.is_absolute():
    RUNTIME_DIR = ROOT_DIR / RUNTIME_DIR

# NLU settings
RANDOM_SEED = 42
INTENT_CONFIDENCE_THRESHOLD = float(os.getenv("SIP_INTENT_THRESHOLD", "0.20"))
FAQ_MIN_SCORE = float(os.getenv("SIP_FAQ_MIN_SCORE", "0.25"))


def today() -> date:
    """Reference date. Tests pin it with SIP_TODAY so 'by 2036' is deterministic."""
    value = os.getenv("SIP_TODAY")
    return date.fromisoformat(value) if value else date.today()


def mock_failure_mode() -> str:
    """Failure injection for the mock SIP service: none | once | always."""
    return os.getenv("SIP_MOCK_FAILURE", "none").strip().lower()
