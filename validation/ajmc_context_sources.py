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

DEV_BLOB = development.DEV_BLOB
DEV_BYTES = development.DEV_BYTES


def transcription_manifest(pages, tree):
    images = {row["path"] for row in tree["tree"] if row["path"].endswith(".png")}
    selected = {}
    for row in tree["tree"]:
        match = inventory.LINE.fullmatch(row["path"])
        if not match or match["side"] != "gt.txt":
            continue
        page = (match["work"], match["page"])
        if page in pages and row["path"].removesuffix(".gt.txt") + ".png" in images:
            selected[Path(row["path"]).name] = row
    return selected


def page_lines(data_dir, pages, tree):
    output = {}
    for name, row in transcription_manifest(pages, tree).items():
        source = (Path(data_dir) / "lines" / name).read_bytes()
        raw = fetch_ajmc_lines.checked_bytes(name, source, row)
        if len(raw) != row["size"]:
            raise ValueError(f"Wrong byte length for {name}")
        text = raw.decode("utf-8-sig").removesuffix("\n").removesuffix("\r")
        if "\n" in text or "\r" in text:
            raise ValueError(f"Multiple physical lines in {name}")
        line = name.removesuffix(".gt.txt")
        output.setdefault(line.rsplit("_", 1)[0], {})[line] = text
    return output


def fetch_development_lines(data_dir, dev_record, tree, opener=urlopen):
    pages = {(row["work"], row["page"]) for row in dev_record["pages"]}
    manifest = transcription_manifest(pages, tree)
    if len(manifest) != dev_record["eligible_manual_line_pairs"]:
        raise ValueError("Development paired-manual-line inventory differs")
    destination = Path(data_dir) / "lines"
    destination.mkdir(parents=True, exist_ok=True)
    for name, row in manifest.items():
        fetch_ajmc_lines.download(name, row, destination, opener=opener)
    return len(manifest)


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
    dev_pages = {(row["work"], row["page"]) for row in dev_record["pages"]}
    if inventory.training_pages(train_raw).keys() & dev_pages:
        raise ValueError("Development page overlaps the training frame")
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
            name.removesuffix(".gt.txt"): row["sha"]
            for name, row in transcription_manifest(dev_pages, tree).items()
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
        print(json.dumps({"verified_development_transcriptions": acquired}))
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
