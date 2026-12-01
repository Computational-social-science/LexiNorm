"""Build the fixed software documentation corpus from local Git or verified ZIPs.

Supply bare or ordinary Git repositories with the registered commits, or ZIPs
containing the selected original documents and license under the GitHub archive
prefix. ZIPs need the same adjacent .trees.json path inventory as the original
context builder. The root and ancestor responses are nonrecursive. The final
subtree response is recursive and must contain the entire tracked subtree.
"""

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

try:
    from . import lexinorm_context_corpus as shared
except ImportError:
    import lexinorm_context_corpus as shared


@dataclass(frozen=True)
class Release:
    source: shared.Source
    tag: str
    suffixes: tuple[str, ...]
    license_path: str


RELEASES = (
    Release(
        shared.Source(
            "git",
            "https://github.com/git/git",
            "777489f9e09c8d0dd6b12f9d90de6376330577a2",
            "Documentation/RelNotes/",
            ".txt",
            "GPL-2.0-only",
            "e4e659abcf688f66c03918bfaf0ada121e850ff1",
        ),
        "v2.47.0",
        (".txt",),
        "COPYING",
    ),
    Release(
        shared.Source(
            "llvm",
            "https://github.com/llvm/llvm-project",
            "a4bf6cd7cfb1a1421ba92bca9d017b49936c55e4",
            "clang/docs/",
            ".rst",
            "Apache-2.0 WITH LLVM-exception",
            "acecb19475e02c8d119b0b42959879ec8c73ac8e",
        ),
        "llvmorg-19.1.0",
        (".rst", ".md"),
        "LICENSE.TXT",
    ),
    Release(
        shared.Source(
            "cpython",
            "https://github.com/python/cpython",
            "60403a5409ff2c3f3b07dd2ca91a7a3e096839c7",
            "Doc/whatsnew/",
            ".rst",
            "PSF-2.0",
            "ed4b2f783624aede5e79a73a2375d2db521fbf72",
        ),
        "v3.13.0",
        (".rst",),
        "LICENSE",
    ),
)

GIT_ITEM = re.compile(r"^ \* (\S.*)$")
GIT_CONTINUATION = re.compile(r"^ {3}(\S.*)$")
CONTRACT = (
    "Before applying the shared extractor to Git release notes, remove the "
    "prefix of first-level items (' * ') and consecutive three-space "
    "continuations. Blank lines, deeper indentation and all other lines end "
    "a continuation. Keep physical lines and document boundaries. "
    "RST uses the shared non-Markdown branch. " + shared.CONTRACT
)


def extract(raw: bytes, name: str, suffix: str) -> str:
    if name == "git":
        out = []
        in_item = False
        for line in raw.decode("utf-8-sig").splitlines():
            match = GIT_ITEM.fullmatch(line)
            if not match and in_item:
                match = GIT_CONTINUATION.fullmatch(line)
            in_item = match is not None
            out.append(match[1] if match else line)
        raw = "\n".join(out).encode("utf-8")
    return shared.extract(raw, suffix)


def build(repositories: dict[str, Path], output_dir: Path) -> None:
    records = []
    sources = []
    licenses = {}
    for release in RELEASES:
        source = release.source
        path = repositories[source.name]
        store = (
            shared.Archive(path, source)
            if path.suffix == ".zip"
            else shared.Git(path, source)
        )
        entries = store.entries(source.root)
        paths = sorted(path for path in entries if path.endswith(release.suffixes))
        if not paths:
            raise ValueError(f"{source.name}: no eligible documentation paths")
        license_oid = store.entries(release.license_path)[release.license_path]
        license_raw = shared._read(store, release.license_path, license_oid)
        license_file = f"{source.name}-license.txt"
        licenses[license_file] = license_raw
        documents = []
        for path in paths:
            oid = entries[path]
            raw = shared._read(store, path, oid)
            doc_id = f"{source.name}:{path}"
            text = extract(raw, source.name, Path(path).suffix)
            documents.append(
                {
                    "id": doc_id,
                    "path": path,
                    "git_blob_sha1": oid,
                    "sha256": shared._sha256(raw),
                    "bytes": len(raw),
                    "extracted_lines": len(text.splitlines()),
                    "included": bool(text),
                }
            )
            if text:
                records.append({"id": doc_id, "text": text})
        included = sum(doc["included"] for doc in documents)
        if not included:
            raise ValueError(
                f"{source.name}: all eligible documents yielded empty text"
            )
        sources.append(
            {
                "project": source.name,
                "repository": source.url,
                "tag": release.tag,
                "revision": source.revision,
                "git_root_tree_sha1": source.tree,
                "root": source.root,
                "suffixes": release.suffixes,
                "eligible_files": len(paths),
                "included_documents": included,
                "empty_documents": len(paths) - included,
                "license": {
                    "id": source.license_id,
                    "path": release.license_path,
                    "source_url": f"{source.url}/blob/{source.revision}/{release.license_path}",
                    "local_file": license_file,
                    "git_blob_sha1": license_oid,
                    "sha256": shared._sha256(license_raw),
                    "bytes": len(license_raw),
                },
                "documents": documents,
            }
        )

    corpus = shared._jsonl(records)
    manifest = {
        "schema": "lexinorm-software-context-v1",
        "selection": "all tracked regular files with registered suffixes, sorted paths within each registered release",
        "extraction": CONTRACT,
        "extractor_sha256_lf": {
            path.name: shared._sha256(path.read_bytes().replace(b"\r\n", b"\n"))
            for path in (Path(__file__), Path(shared.__file__))
        },
        "sources": sources,
        "corpus": {
            "file": "corpus.jsonl",
            "sha256": shared._sha256(corpus),
            "bytes": len(corpus),
            "documents": len(records),
        },
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "corpus.jsonl").write_bytes(corpus)
    for filename, raw in licenses.items():
        (output_dir / filename).write_bytes(raw)
    (output_dir / "provenance.json").write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for release in RELEASES:
        parser.add_argument(f"--{release.source.name}", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    build(
        {
            release.source.name: getattr(args, release.source.name)
            for release in RELEASES
        },
        args.output_dir,
    )


if __name__ == "__main__":
    main()
