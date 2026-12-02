import hashlib
from io import BytesIO

import pytest

from validation import fetch_ajmc_lines as fetcher


def git_blob(raw):
    return hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()


def make_tree(paths):
    return {
        "sha": fetcher.GT_COMMIT,
        "truncated": False,
        "tree": [
            {"path": path, "type": "blob", "sha": git_blob(path.encode())}
            for path in paths
        ],
    }


def test_malformed_or_unregistered_manifest_fails_closed(monkeypatch):
    monkeypatch.setattr(fetcher, "checked_line_list", lambda _raw: None)
    monkeypatch.setattr(
        fetcher,
        "ground_truth",
        lambda _tree: ({("cu31924087948174", "0035"): 1}, {}),
    )
    with pytest.raises(ValueError, match="count differ"):
        fetcher.manifest(make_tree(["data/work/GT-pairs/work_0035_1.gt.txt"]))

    with pytest.raises(ValueError, match="count differ"):
        fetcher.manifest(
            make_tree(
                ["data/cu31924087948174/GT-pairs/" "cu31924087948174_9999_1.gt.txt"]
            )
        )


def test_wrong_directory_work_is_rejected(monkeypatch):
    monkeypatch.setattr(fetcher, "checked_line_list", lambda _raw: None)
    monkeypatch.setattr(fetcher, "ground_truth", lambda _tree: ({}, {}))
    path = "data/work/GT-pairs/cu31924087948174_0035_1.gt.txt"
    with pytest.raises(ValueError, match="count differ"):
        fetcher.manifest(make_tree([path]))


def test_blob_mismatch_is_never_written_as_a_cached_file(tmp_path):
    expected = {"sha": git_blob(b"verified text")}

    def fake_open(_request, timeout):
        assert timeout == 20
        return BytesIO(b"wrong text")

    record = {
        "path": "data/cu31924087948174/GT-pairs/cu31924087948174_0035_1.gt.txt",
        **expected,
    }
    with pytest.raises(RuntimeError, match="Unable to acquire"):
        fetcher.download(
            "cu31924087948174_0035_1.gt.txt",
            record,
            tmp_path,
            opener=fake_open,
            retries=1,
        )
    assert not (tmp_path / "cu31924087948174_0035_1.gt.txt").exists()
    assert not list(tmp_path.glob("*.part"))


def test_wrong_size_and_filename_are_rejected():
    expected = {"sha": git_blob(b"ok")}
    with pytest.raises(ValueError, match="filename"):
        fetcher.checked_bytes("../line.gt.txt", b"ok", expected)
    with pytest.raises(ValueError, match="blob"):
        fetcher.checked_bytes("cu31924087948174_0035_1.gt.txt", b"bad", expected)


def test_manifest_contains_exactly_registered_pages(monkeypatch):
    monkeypatch.setattr(fetcher, "checked_line_list", lambda _tree: None)
    monkeypatch.setattr(
        fetcher,
        "ground_truth",
        lambda _tree: ({page: 100 for page in fetcher.PAGES}, {}),
    )
    paths = []
    for work, page in sorted(fetcher.PAGES):
        paths.extend(
            f"data/{work}/GT-pairs/{work}_{page}_{line}.gt.txt" for line in range(1, 60)
        )
    tree = make_tree(paths[:413])
    selected = fetcher.manifest(tree)
    assert len(selected) == 413
    pages = {"_".join(name.rsplit("_", 2)[:2]) for name in selected}
    assert len(pages) == 7
