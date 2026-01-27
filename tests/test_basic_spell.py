import os

from src.spelling_checker.sample_data import generate_all


def test_sample_data_generation(tmp_path, monkeypatch):
    # Use a temporary data dir
    monkeypatch.setenv("SPELLING_DATA_DIR", str(tmp_path))
    files = generate_all()
    assert "csv" in files and "existing" in files and "whitelist" in files
    for v in files.values():
        assert os.path.exists(v)
