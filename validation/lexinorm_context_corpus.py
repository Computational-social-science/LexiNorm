"""Build the frozen English context development corpus from local source data.

From LexiNorm, with the two pinned revisions already fetched into ordinary or
bare local Git repositories:

    python validation/lexinorm_context_corpus.py --django PATH --kubernetes PATH \
        --output-dir .local-data/context-development

Each PATH can also be a ZIP with files under the GitHub archive prefix
<repository>-<commit>/ and an adjacent <ZIP-stem>.trees.json. The inventory
maps the root (empty string) and successive repository-relative ancestor
paths to nonrecursive GitHub Git Trees API responses. The key for the
documentation directory itself maps to its recursive response.

Only tracked regular files with the source-specific suffix under its English
documentation subtree are eligible. The first 100 per source are selected by
case-sensitive order of the full repository-relative path, before extraction.
Business logic never reads the working copy or contacts the network.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from zipfile import ZipFile


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    revision: str
    root: str
    suffix: str
    license_id: str
    tree: str


SOURCES = (
    Source(
        "django",
        "https://github.com/django/django",
        "fe7b7dc8b47937e6e4e7979a8b2ec1ba0fa122b2",
        "docs/topics/",
        ".txt",
        "BSD-3-Clause",
        "e3f845a9eb6a9e53f3fb41d0b5bc1d0a96790568",
    ),
    Source(
        "kubernetes",
        "https://github.com/kubernetes/website",
        "0458d998eb8dec8fccfdf60f993cf87803504d05",
        "content/en/docs/concepts/",
        ".md",
        "CC-BY-4.0",
        "11c00e0b110c802e2d5d5d0a867d165fed9ab18c",
    ),
)
LIMIT = 100
CONTRACT = (
    "Decode strict UTF-8 (optional BOM), normalizing physical line endings to LF. "
    "Omit leading Markdown YAML or TOML front matter, fenced Markdown and raw "
    "HTML code blocks, reStructuredText doctests, comments, directives, "
    "headings with adornments and "
    "leading syntax for lists, quotations, HTML and table rows. Omit every "
    "indented line or line with unresolved inline markup. Source lines are "
    "hard boundaries; a run of skipped lines becomes a single blank line. "
    "An empty extract is recorded and skipped without replacement."
)
_ADORNMENT = re.compile(r"^([-=`~^:\"'_*+.#])\1{2,}$")
_BLOCK_START = re.compile(r"^(?:\.\.(?:\s|$)|[:>|#]|[-+*]\s|\d+[.)]\s)")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_RAW_HTML = re.compile(r"<(pre|script|style|textarea)(?:\s|>)", re.I)
_INLINE_SYNTAX = re.compile(r"`|[\[\]<>*_|\\]|\{\{|\}\}|::|https?://")


def extract(raw: bytes, suffix: str) -> str:
    lines = raw.decode("utf-8-sig").splitlines()
    markdown = suffix == ".md"
    if markdown and lines and lines[0].strip() in ("---", "+++"):
        delimiter = lines[0].strip()
        end = next(
            (i for i, line in enumerate(lines[1:], 1) if line.strip() == delimiter),
            len(lines),
        )
        lines = lines[end + 1 :]

    out: list[str] = []
    fence = ""
    closer = ""
    skip_until_blank = False
    for i, line in enumerate(lines):
        clean = line.strip()
        if fence:
            match = _FENCE.fullmatch(line)
            if match and match[1].startswith(fence) and not match[2].strip():
                fence = ""
        elif closer:
            if closer in line.lower():
                closer = ""
        elif markdown and (match := _FENCE.fullmatch(line)):
            fence = match[1]
        elif markdown and "<!--" in line:
            if "-->" not in line.split("<!--", maxsplit=1)[1]:
                closer = "-->"
        elif markdown and (match := _RAW_HTML.search(line)):
            end_tag = f"</{match[1].lower()}>"
            if end_tag not in line.lower()[match.end() :]:
                closer = end_tag
        elif markdown and any(marker in clean for marker in ("{{<", "{{%")):
            for marker, end_tag in (("{{<", ">}}"), ("{{%", "%}}")):
                if (
                    marker in clean
                    and end_tag not in clean.split(marker, maxsplit=1)[1]
                ):
                    closer = end_tag
        elif (
            skip_until_blank
            or (markdown and clean.startswith("<"))
            or (not markdown and clean.startswith(">>>"))
        ):
            skip_until_blank = bool(clean)
        elif (
            clean
            and not line[0].isspace()
            and not _BLOCK_START.match(clean)
            and not _INLINE_SYNTAX.search(clean)
            and not _ADORNMENT.fullmatch(clean)
            and not (i + 1 < len(lines) and _ADORNMENT.fullmatch(lines[i + 1].rstrip()))
        ):
            out.append(clean)
            continue
        if out and out[-1]:
            out.append("")
    return "\n".join(out).rstrip("\n")


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_oid(kind: str, data: bytes) -> str:
    header = f"{kind} {len(data)}\0".encode("ascii")
    return hashlib.sha1(header + data, usedforsecurity=False).hexdigest()


class Git:
    def __init__(self, path: Path, source: Source):
        self.path = path.resolve(strict=True).as_posix()
        self.revision = source.revision
        commit = self.run("cat-file", "commit", self.revision)
        if _git_oid("commit", commit) != self.revision:
            raise ValueError(f"{path}: incorrect bytes for commit {self.revision}")
        self.tree = commit.split(b"\n", 1)[0].removeprefix(b"tree ").decode("ascii")
        if self.tree != source.tree:
            raise ValueError(f"{path}: unexpected root tree {self.tree}")

    def run(self, *args: str) -> bytes:
        env = dict(os.environ, GIT_NO_LAZY_FETCH="1", GIT_NO_REPLACE_OBJECTS="1")
        return subprocess.run(
            ["git", "-c", f"safe.directory={self.path}", "-C", self.path, *args],
            check=True,
            stdout=subprocess.PIPE,
            env=env,
        ).stdout

    def entries(self, root: str) -> dict[str, str]:
        entries = {}
        for entry in self.run("ls-tree", "-r", "-z", self.revision, "--", root).split(
            b"\0"
        ):
            if entry:
                metadata, path = entry.split(b"\t", 1)
                mode, kind, oid = metadata.split()
                if mode in (b"100644", b"100755") and kind == b"blob":
                    entries[path.decode("utf-8")] = oid.decode("ascii")
        return entries

    def read(self, path: str, oid: str) -> bytes:
        return self.run("cat-file", "blob", oid)


class Archive:
    """Verify a path-to-tree chain and recursive subtree from GitHub's Trees API."""

    def __init__(self, path: Path, source: Source):
        self.path = path
        self.prefix = f"{source.url.rsplit('/', 1)[1]}-{source.revision}/"
        inventory = json.loads(path.with_suffix(".trees.json").read_bytes())
        chain = source.root.rstrip("/").split("/")
        basis = source.tree
        self.files = {}
        for i, component in enumerate(chain):
            parent = "/".join(chain[:i])
            basis = self._verify_tree(inventory[parent], basis, parent)[component]
        self._verify_tree(
            inventory[source.root.rstrip("/")], basis, source.root, recursive=True
        )

    def _verify_tree(
        self, response: dict, oid: str, prefix: str, *, recursive: bool = False
    ) -> dict[str, str]:
        if response["truncated"] or response["sha"] != oid:
            raise ValueError(f"{self.path}: incomplete or unexpected tree at {prefix}")
        prefix = prefix.rstrip("/")
        by_parent = defaultdict(list)
        expected = {"": oid}
        direct_entries = {}
        for entry in response["tree"]:
            path = entry["path"]
            parent, _, name = path.rpartition("/")
            if parent and not recursive:
                raise ValueError(f"{self.path}: unexpected nested entry at {path}")
            mode = entry["mode"].lstrip("0")
            blob = entry["sha"]
            key = name.encode("utf-8")
            by_parent[parent].append(
                (key + (b"/" if mode == "40000" else b""), mode, key, blob)
            )
            if "/" in path:
                if mode == "40000":
                    expected[path] = blob
            else:
                direct_entries[name] = blob
                if mode == "40000":
                    expected[name] = blob
            if mode in ("100644", "100755"):
                self.files[f"{prefix}/{path}" if prefix else path] = blob
        # Nonrecursive responses deliberately omit child directory contents.
        directories = expected.keys() | by_parent.keys() if recursive else ("",)
        for path in directories:
            raw = b"".join(
                mode.encode("ascii") + b" " + name + b"\0" + bytes.fromhex(blob)
                for _, mode, name, blob in sorted(by_parent[path])
            )
            if _git_oid("tree", raw) != expected.get(path):
                raise ValueError(f"{self.path}: invalid tree bytes at {prefix}/{path}")
        return direct_entries

    def entries(self, root: str) -> dict[str, str]:
        return {path: oid for path, oid in self.files.items() if path.startswith(root)}

    def read(self, path: str, oid: str) -> bytes:
        with ZipFile(self.path) as archive:
            return archive.read(self.prefix + path)


def _read(store: Git | Archive, path: str, oid: str) -> bytes:
    raw = store.read(path, oid)
    if _git_oid("blob", raw) != oid:
        raise ValueError(f"{path}: incorrect bytes for Git blob {oid}")
    return raw


def _jsonl(data: list[dict[str, str]]) -> bytes:
    return "".join(
        json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n"
        for row in data
    ).encode("utf-8")


def build(repositories: dict[str, Path], output_dir: Path) -> None:
    records: list[dict[str, str]] = []
    sources = []
    licenses = {}
    for source in SOURCES:
        path = repositories[source.name]
        store = Archive(path, source) if path.suffix == ".zip" else Git(path, source)
        entries = store.entries(source.root)
        paths = sorted(path for path in entries if path.endswith(source.suffix))
        if not paths:
            raise ValueError(f"{source.name}: no eligible documentation paths")
        license_oid = store.entries("LICENSE")["LICENSE"]
        license_raw = _read(store, "LICENSE", license_oid)
        license_name = f"{source.name}-LICENSE.txt"
        licenses[license_name] = license_raw
        documents = []
        for path in paths[:LIMIT]:
            oid = entries[path]
            raw = _read(store, path, oid)
            text = extract(raw, source.suffix)
            doc_id = f"{source.name}:{path}"
            documents.append(
                {
                    "path": path,
                    "git_blob_sha1": oid,
                    "raw_bytes": len(raw),
                    "raw_sha256": _sha256(raw),
                    "id": doc_id,
                    "extracted_lines": len(text.splitlines()),
                    "included": bool(text),
                }
            )
            if text:
                records.append({"id": doc_id, "text": text})
        included = sum(doc["included"] for doc in documents)
        if not included:
            raise ValueError(
                f"{source.name}: all selected documents yielded empty text"
            )
        sources.append(
            {
                "project": source.name,
                "repository": source.url,
                "revision": source.revision,
                "git_root_tree_sha1": source.tree,
                "root": source.root,
                "suffix": source.suffix,
                "eligible_files": len(paths),
                "selected_files": len(documents),
                "included_documents": included,
                "empty_selected_documents": len(documents) - included,
                "license": {
                    "id": source.license_id,
                    "source_url": f"{source.url}/blob/{source.revision}/LICENSE",
                    "local_file": license_name,
                    "git_blob_sha1": license_oid,
                    "sha256": _sha256(license_raw),
                },
                "documents": documents,
            }
        )

    corpus = _jsonl(records)
    manifest = {
        "purpose": "development only; exclude both repository lineages from test",
        "schema": "lexinorm-context-corpus-v1",
        "selection": f"first {LIMIT} at most, sorted regular tracked paths, per source",
        "extraction": CONTRACT,
        "extractor_sha256_lf": _sha256(
            Path(__file__).read_bytes().replace(b"\r\n", b"\n")
        ),
        "sources": sources,
        "corpus": {
            "file": "corpus.jsonl",
            "sha256": _sha256(corpus),
            "bytes": len(corpus),
            "documents": len(records),
            "format": "UTF-8 JSONL, LF, one object with id and text per document",
        },
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "corpus.jsonl").write_bytes(corpus)
    for name, raw in licenses.items():
        (output_dir / name).write_bytes(raw)
    (output_dir / "provenance.json").write_bytes(
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for source in SOURCES:
        parser.add_argument(f"--{source.name}", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    repositories = {source.name: getattr(args, source.name) for source in SOURCES}
    build(repositories, args.output_dir)


if __name__ == "__main__":
    main()
