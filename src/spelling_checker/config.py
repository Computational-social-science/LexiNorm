"""Resolve runtime configuration without creating or modifying data."""

import os
from pathlib import Path
from typing import Optional, Union

DataDir = Union[str, Path]
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def selected_data_dir(data_dir: Optional[DataDir] = None) -> Optional[Path]:
    if data_dir is not None:
        return Path(data_dir).expanduser()
    configured = os.environ.get("LEXINORM_DATA_DIR") or os.environ.get(
        "SPELLING_DATA_DIR"
    )
    return Path(configured).expanduser() if configured else None


def get_data_dir() -> Path:
    """Resolve paths for the explicit legacy dictionary-building commands."""
    return selected_data_dir() or DEFAULT_DATA_DIR


def get_data_path(filename: str) -> str:
    return str(get_data_dir() / filename)
