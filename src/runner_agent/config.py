from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_YAML = PROJECT_ROOT / "data.yaml"
DEFAULT_MODEL = "yolo11n.pt"


def configured_data_yaml(value: str | None = None) -> Path:
    """Resolve an explicit dataset config, then the environment, then local default."""
    candidate = value or os.getenv("RUNNER_DATA_YAML") or str(DEFAULT_DATA_YAML)
    return Path(candidate).expanduser().resolve()

