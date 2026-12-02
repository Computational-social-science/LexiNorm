"""Verify and load the seven public training-page transcription inventories."""

import json
from pathlib import Path

if __package__:
    from . import ajmc_train_pages as inventory
else:
    import ajmc_train_pages as inventory

PAGES = {
    "cu31924087948174_0035": 49,
    "cu31924087948174_0040": 49,
    "cu31924087948174_0051": 74,
    "cu31924087948174_0063": 88,
    "sophoclesplaysa05campgoog_0014": 29,
    "sophoclesplaysa05campgoog_0050": 40,
    "sophoclesplaysa05campgoog_0146": 84,
}


def load_frame(data_dir):
    data_dir = Path(data_dir)
    training = (data_dir / "ajmc-v0.4-train-en.tsv").read_bytes()
    tree_raw = (data_dir / "gt-tree.json").read_bytes()
    frame = inventory.run(training, tree_raw)
    tree = json.loads(tree_raw)
    lines = {page: {} for page in PAGES}
    for item in tree["tree"]:
        match = inventory.LINE.fullmatch(item["path"])
        if not match or match["side"] != "gt.txt":
            continue
        page = f'{match["work"]}_{match["page"]}'
        if page not in lines:
            continue
        name = f'{page}_{match["line"]}'
        raw = (data_dir / "lines" / (name + ".gt.txt")).read_bytes()
        if len(raw) != item["size"] or inventory.git_blob(raw) != item["sha"]:
            raise ValueError("Manual transcription failed immutable blob check")
        text = raw.decode("utf-8-sig").removesuffix("\n").removesuffix("\r")
        if "\n" in text or "\r" in text:
            raise ValueError(f"Multiple physical lines in registered line file {name}")
        lines[page][name] = text
    if {page: len(items) for page, items in lines.items()} != PAGES:
        raise ValueError("Seven-page transcription scope differs")
    bindings = {
        "training_blob": frame["named_entity_git_blob"],
        "ocr_commit": frame["ocr_commit"],
        "line_inventory_sha256": frame["ocr_line_path_and_blob_sha256"],
        "lines_per_page": dict(PAGES),
    }
    return training, lines, bindings
