import os
from pathlib import Path

# Base data directory can be overridden with SPELLING_DATA_DIR env var
DEFAULT_DATA_DIR = Path(
    os.environ.get("SPELLING_DATA_DIR", Path(__file__).parent.parent / "data")
)


def get_data_dir():
    """Return Path to data directory (create if missing)."""
    d = Path(os.environ.get("SPELLING_DATA_DIR", DEFAULT_DATA_DIR))
    try:
        d.mkdir(parents=True, exist_ok=True)
    except Exception:
        # If creation fails, just return the Path object
        pass
    return d


def get_data_path(filename: str) -> str:
    """Return absolute path for a data file located in the data dir.
    If filename is already an absolute path, return it unchanged.
    """
    p = Path(filename)
    if p.is_absolute():
        return str(p)
    return str(get_data_dir() / filename)
