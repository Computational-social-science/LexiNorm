"""Load disjoint AjMC training and development context frames."""

import argparse
import json
from pathlib import Path
from urllib.request import urlopen

if __package__:
    from . import ajmc_dev_pages as development
    from . import ajmc_span_sources as training_sources
    from . import ajmc_train_pages as inventory
    from . import fetch_ajmc_lines
    from .ajmc_context_study import nearest_controls
    from .ajmc_span_locator import wrong_pages
else:
    import ajmc_dev_pages as development
    import ajmc_span_sources as training_sources
    import ajmc_train_pages as inventory
    import fetch_ajmc_lines
    from ajmc_context_study import nearest_controls
    from ajmc_span_locator import wrong_pages

DEV_BLOB = "c8184f186a125984047cdcbde4f8856416a7e0cb"
DEV_BYTES = 220743
DEV_PAGES = {("cu31924087948174", "0083")}
DEV_RAW_URL = (
    "https://raw.githubusercontent.com/AjaxMultiCommentary/AjMC-NE-corpus/"
    f"{inventory.NE_COMMIT}/{development.NE_PATH}"
)


def page_lines(data_dir, pages, tree):
    selected = {}
    selected_pages = set()
    pairs, _ = inventory.ground_truth(tree)
    for row in tree["tree"]:
        match = inventory.LINE.fullmatch(row["path"])
        if not match or match["side"] != "gt.txt":
            continue
        work, page, line, _ = match.groups()
        key = (work, page)
        if key not in pages:
            continue
        if key not in pairs:
            raise ValueError("Selected page lacks paired scan lines")
        selected_pages.add(key)
        name = f"{work}_{page}_{line}.gt.txt"
        local = Path(data_dir) / "lines" / name
        expected = {"path": row["path"], "sha": row["sha"]}
        raw = fetch_ajmc_lines.checked_bytes(name, local.read_bytes(), expected)
        text = raw.decode("utf-8-sig").removesuffix("\n").removesuffix("\r")
        if "\n" in text or "\r" in text:
            raise ValueError(f"Multiple physical lines in {name}")
        selected.setdefault(f"{work}_{page}", {})[name.removesuffix(".gt.txt")] = text
    if selected_pages != pages:
        raise ValueError("Selected page line inventory differs")
    return selected


def fetch_development_lines(data_dir, dev_record, tree, opener=urlopen):
    pages = {(row["work"], row["page"]) for row in dev_record["pages"]}
    if pages != DEV_PAGES:
        raise ValueError("Pinned disjoint development page set differs")
    selected = {}
    paired, _ = inventory.ground_truth(tree)
    for row in tree["tree"]:
        match = inventory.LINE.fullmatch(row["path"])
        if not match or match["side"] != "gt.txt":
            continue
        work, page, line, _ = match.groups()
        key = (work, page)
        if key not in pages:
            continue
        if key not in paired:
            raise ValueError("Development transcription lacks paired image")
        name = f"{work}_{page}_{line}.gt.txt"
        record = {"path": row["path"], "sha": row["sha"]}
        _, raw = fetch_ajmc_lines.download(
            name, record, Path(data_dir) / "lines", opener=opener
        )
        selected.setdefault(f"{work}_{page}", {})[name.removesuffix(".gt.txt")] = (
            raw.decode("utf-8-sig").removesuffix("\n").removesuffix("\r")
        )
    if sum(len(lines) for lines in selected.values()) != 57:
        raise ValueError("Development page transcription count differs")
    return selected


def frames(data_dir=".local-data/ajmc-source"):
    data_dir = Path(data_dir)
    train_path = data_dir / "ajmc-v0.4-train-en.tsv"
    dev_path = data_dir / "ajmc-v0.4-dev-en.tsv"
    tree_path = data_dir / "gt-tree.json"
    train_raw = train_path.read_bytes()
    dev_raw = dev_path.read_bytes()
    if len(dev_raw) != DEV_BYTES or inventory.git_blob(dev_raw) != DEV_BLOB:
        raise ValueError("Development source does not match official pinned blob")
    tree_raw = tree_path.read_bytes()
    tree = json.loads(tree_raw)
    dev_record = development.run(dev_raw, tree_raw, train_raw)
    train_frame, train_lines, train_bindings = training_sources.load_frame(data_dir)
    train_pages = {tuple(key.rsplit("_", 1)) for key in train_lines}
    dev_pages = {(row["work"], row["page"]) for row in dev_record["pages"]}
    if train_pages & dev_pages:
        raise ValueError("Development source shares a page with training")
    extra_training = {
        tuple(row)
        for row in inventory.training_pages(train_raw)
        if tuple(row) not in train_pages
    }
    if extra_training & dev_pages:
        raise ValueError("Development page is not disjoint from full training frame")
    dev_lines = page_lines(data_dir, dev_pages, tree)
    train_scan = nearest_controls(dev_lines, train_lines)
    if set(train_scan) != set(dev_lines):
        raise ValueError("Development page has no nearest same-work train scan")
    combined = {**train_lines, **dev_lines}
    bindings = {
        **train_bindings,
        "development_blob": DEV_BLOB,
        "development_bytes": DEV_BYTES,
        "development_path": development.NE_PATH,
        "development_disjoint_page_inventory": dev_record,
        "training_scan_for_development_page": train_scan,
        "development_line_blobs": {
            row["path"].rsplit("/", 1)[-1].removesuffix(".gt.txt"): row["sha"]
            for row in tree["tree"]
            if row["path"].endswith(".gt.txt")
            and any(
                f"/{work}/GT-pairs/{work}_{page}_" in row["path"]
                for work, page in dev_pages
            )
        },
    }
    return bindings, {
        "training": (train_frame, train_lines, wrong_pages(train_lines)),
        "development": (dev_raw, combined, train_scan),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path, default=Path(".local-data/ajmc-source")
    )
    parser.add_argument("--fetch-lines", action="store_true")
    args = parser.parse_args()
    if args.fetch_lines:
        data_dir = args.data_dir
        dev_raw = (data_dir / "ajmc-v0.4-dev-en.tsv").read_bytes()
        train_raw = (data_dir / "ajmc-v0.4-train-en.tsv").read_bytes()
        tree_raw = (data_dir / "gt-tree.json").read_bytes()
        if len(dev_raw) != DEV_BYTES or inventory.git_blob(dev_raw) != DEV_BLOB:
            parser.error("Development source does not match official pinned blob")
        record = development.run(dev_raw, tree_raw, train_raw)
        acquired = fetch_development_lines(data_dir, record, json.loads(tree_raw))
        print(
            json.dumps(
                {
                    "fetched_development_pages": sorted(acquired),
                    "page_count": len(acquired),
                }
            )
        )
        return
    bindings, result = frames(args.data_dir)
    print(
        json.dumps(
            {
                "bindings": bindings,
                "frames": {
                    key: {"mentions_bytes": len(value[0]), "pages": len(value[1])}
                    for key, value in result.items()
                },
            },
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()
