"""Read and build a document-frequency index for split-veto evidence."""

import hashlib
import json
import os
import re
import sqlite3
import tempfile
import unicodedata
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

SCHEMA_VERSION = 1
_APPLICATION_ID = 0x4C584243  # LXBC
_ASCII_WORD = re.compile(r"[A-Za-z]+")
_HORIZONTAL = re.compile(r"[ \t]+")
_APOSTROPHES = "'’"


class BoundaryContextError(ValueError):
    """The context corpus or index could not be used."""


@dataclass(frozen=True)
class BoundaryProvenance:
    corpus_sha256: str
    input_documents: int
    unique_documents: int


@dataclass(frozen=True)
class FlankEvidence:
    anchor: str
    closed_df: int
    open_df: int


@dataclass(frozen=True)
class BoundaryEvidence:
    left: FlankEvidence | None
    right: FlankEvidence | None

    @property
    def veto(self) -> bool:
        flanks = tuple(flank for flank in (self.left, self.right) if flank is not None)
        return any(flank.closed_df >= 2 for flank in flanks) and all(
            flank.open_df == 0 for flank in flanks
        )


def _word_constituent(character: str) -> bool:
    category = unicodedata.category(character)
    return character.isalnum() or category.startswith("M") or category in {"Pc", "Cf"}


def _joins_word(text: str, adjoining: int, direction: int) -> bool:
    if not 0 <= adjoining < len(text):
        return False
    character = text[adjoining]
    beyond = adjoining + direction
    return _word_constituent(character) or (
        character in _APOSTROPHES
        and 0 <= beyond < len(text)
        and _word_constituent(text[beyond])
    )


def _whole_word(text: str, start: int, end: int) -> bool:
    return not (_joins_word(text, start - 1, -1) or _joins_word(text, end, 1))


def _word_runs(text: str) -> Iterator[list[str]]:
    """Yield ASCII word runs separated internally by spaces or tabs only."""
    run: list[str] = []
    previous_end = 0
    for match in _ASCII_WORD.finditer(text):
        start, end = match.span()
        if not _whole_word(text, start, end):
            continue
        if run and not _HORIZONTAL.fullmatch(text, previous_end, start):
            yield run
            run = []
        run.append(match[0].lower())
        previous_end = end
    if run:
        yield run


def _anchor(text: str, position: int, direction: int) -> str | None:
    offset = -1 if direction < 0 else 0
    cursor = position + offset
    while 0 <= cursor < len(text) and text[cursor] in " \t":
        cursor += direction
    if cursor == position + offset:
        return None
    near = cursor
    while 0 <= cursor < len(text) and _ASCII_WORD.fullmatch(text[cursor]):
        cursor += direction
    start, end = (cursor + 1, near + 1) if direction < 0 else (near, cursor)
    if start < end and _whole_word(text, start, end):
        return text[start:end].lower()
    return None


def _read_provenance(connection: sqlite3.Connection) -> BoundaryProvenance:
    application_id = connection.execute("PRAGMA application_id").fetchone()[0]
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    if application_id != _APPLICATION_ID or version != SCHEMA_VERSION:
        raise BoundaryContextError(
            "Unrecognized boundary context index format or version"
        )
    metadata = dict(connection.execute("SELECT key, value FROM metadata"))
    corpus_sha256 = metadata.get("corpus_sha256")
    input_documents = metadata.get("input_documents")
    unique_documents = metadata.get("unique_documents")
    if (
        metadata.get("schema_version") != str(SCHEMA_VERSION)
        or not isinstance(corpus_sha256, str)
        or not re.fullmatch(r"[a-f0-9]{64}", corpus_sha256)
        or not isinstance(input_documents, str)
        or not re.fullmatch(r"0|[1-9][0-9]{0,18}", input_documents)
        or not isinstance(unique_documents, str)
        or not re.fullmatch(r"0|[1-9][0-9]{0,18}", unique_documents)
        or int(unique_documents) > int(input_documents)
        or bool(int(unique_documents)) != bool(int(input_documents))
    ):
        raise BoundaryContextError("Invalid boundary context index metadata")
    return BoundaryProvenance(
        corpus_sha256, int(input_documents), int(unique_documents)
    )


class BoundaryContext:
    """Query an explicitly selected index without keeping a file handle open."""

    def __init__(self, path: str | os.PathLike[str]):
        self.path = Path(path).resolve()
        self._uri = self.path.as_uri() + "?mode=ro"
        try:
            with closing(self._connect()) as connection:
                connection.execute("BEGIN")
                self.provenance = _read_provenance(connection)
                for name, columns in (
                    ("metadata", [("key", "TEXT", 1), ("value", "TEXT", 0)]),
                    ("ngrams", [("gram", "TEXT", 1), ("df", "INTEGER", 0)]),
                ):
                    actual = [
                        (column[1], column[2], column[5])
                        for column in connection.execute(f"PRAGMA table_info({name})")
                    ]
                    if actual != columns:
                        raise BoundaryContextError(
                            f"Invalid boundary context {name} table"
                        )
        except sqlite3.Error as exc:
            raise BoundaryContextError(
                f"Cannot read boundary context index {self.path}: {exc}"
            ) from exc

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._uri, uri=True)

    def _frequency(self, connection: sqlite3.Connection, gram: str) -> int:
        row = connection.execute(
            "SELECT df FROM ngrams WHERE gram = ?", (gram,)
        ).fetchone()
        if row is None:
            return 0
        value = row[0]
        if type(value) is not int or not 1 <= value <= self.provenance.unique_documents:
            raise BoundaryContextError(f"Invalid document frequency for {gram!r}")
        return value

    def evidence(
        self, text: str, start: int, end: int, first: str, second: str
    ) -> BoundaryEvidence:
        """Return available flank anchors and their two competing counts."""
        if not 0 <= start < end <= len(text) or not first or not second:
            return BoundaryEvidence(None, None)
        candidate = text[start:end]
        if not (
            _ASCII_WORD.fullmatch(candidate)
            and _ASCII_WORD.fullmatch(first)
            and _ASCII_WORD.fullmatch(second)
            and candidate.lower() == first.lower() + second.lower()
            and _whole_word(text, start, end)
        ):
            return BoundaryEvidence(None, None)
        left = _anchor(text, start, -1)
        right = _anchor(text, end, 1)
        if left is None and right is None:
            return BoundaryEvidence(None, None)

        closed = candidate.lower()
        opened = f"{first.lower()} {second.lower()}"
        try:
            with closing(self._connect()) as connection:
                connection.execute("BEGIN")
                if _read_provenance(connection) != self.provenance:
                    raise BoundaryContextError(
                        "Boundary context index changed since it was opened"
                    )
                left_evidence = (
                    FlankEvidence(
                        left,
                        self._frequency(connection, f"{left} {closed}"),
                        self._frequency(connection, f"{left} {opened}"),
                    )
                    if left is not None
                    else None
                )
                right_evidence = (
                    FlankEvidence(
                        right,
                        self._frequency(connection, f"{closed} {right}"),
                        self._frequency(connection, f"{opened} {right}"),
                    )
                    if right is not None
                    else None
                )
        except sqlite3.Error as exc:
            raise BoundaryContextError(
                f"Cannot query boundary context index {self.path}: {exc}"
            ) from exc
        return BoundaryEvidence(left_evidence, right_evidence)

    def veto(self, text: str, start: int, end: int, first: str, second: str) -> bool:
        return self.evidence(text, start, end, first, second).veto


def _read_document(raw_line: bytes, line_number: int) -> tuple[str, str]:
    try:
        document = json.loads(
            raw_line.decode("utf-8"),
            object_pairs_hook=_unique_json_fields,
            parse_constant=_invalid_json_constant,
        )
        if isinstance(document, dict):
            doc_id = document.get("id")
            text = document.get("text")
            if isinstance(doc_id, str) and doc_id.strip() and isinstance(text, str):
                doc_id.encode("utf-8")
                text.encode("utf-8")
                return doc_id, text
    except (ValueError, RecursionError) as exc:
        raise BoundaryContextError(
            f"Malformed corpus record on line {line_number}: {exc}"
        ) from exc
    raise BoundaryContextError(
        f"Expected a nonempty string id and string text on corpus line {line_number}"
    )


def _unique_json_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields: dict[str, object] = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"Duplicate JSON field {key!r}")
        fields[key] = value
    return fields


def _invalid_json_constant(value: str) -> None:
    raise ValueError(f"Invalid JSON constant {value!r}")


def _populate(corpus: Path, connection: sqlite3.Connection) -> BoundaryProvenance:
    connection.executescript(f"""
        PRAGMA application_id = {_APPLICATION_ID};
        PRAGMA user_version = {SCHEMA_VERSION};
        PRAGMA temp_store = FILE;
        CREATE TABLE metadata (key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID;
        CREATE TABLE ngrams (
            gram TEXT PRIMARY KEY,
            df INTEGER NOT NULL CHECK (typeof(df) = 'integer' AND df > 0)
        ) WITHOUT ROWID;
        CREATE TEMP TABLE document_ids (id TEXT PRIMARY KEY) WITHOUT ROWID;
        CREATE TEMP TABLE signatures (sha256 BLOB PRIMARY KEY) WITHOUT ROWID;
        """)
    corpus_digest = hashlib.sha256()
    total = unique = 0
    with corpus.open("rb") as source, connection:
        for total, raw_line in enumerate(source, 1):
            corpus_digest.update(raw_line)
            doc_id, text = _read_document(raw_line, total)
            try:
                connection.execute("INSERT INTO document_ids VALUES (?)", (doc_id,))
            except sqlite3.IntegrityError as exc:
                raise BoundaryContextError(
                    f"Duplicate document id on corpus line {total}: {doc_id!r}"
                ) from exc

            signature = hashlib.sha256()
            grams: set[str] = set()
            for run in _word_runs(text):
                signature.update((" ".join(run) + "\n").encode("ascii"))
                grams.update(f"{a} {b}" for a, b in zip(run, run[1:]))
                grams.update(f"{a} {b} {c}" for a, b, c in zip(run, run[1:], run[2:]))
            inserted = connection.execute(
                "INSERT OR IGNORE INTO signatures VALUES (?)", (signature.digest(),)
            )
            if inserted.rowcount == 0:
                continue
            unique += 1
            connection.executemany(
                "INSERT INTO ngrams VALUES (?, 1) "
                "ON CONFLICT(gram) DO UPDATE SET df = df + 1",
                ((gram,) for gram in sorted(grams)),
            )

        provenance = BoundaryProvenance(corpus_digest.hexdigest(), total, unique)
        connection.executemany(
            "INSERT INTO metadata VALUES (?, ?)",
            (
                ("schema_version", str(SCHEMA_VERSION)),
                ("corpus_sha256", provenance.corpus_sha256),
                ("input_documents", str(total)),
                ("unique_documents", str(unique)),
            ),
        )
    return provenance


def build_boundary_context(
    corpus: str | os.PathLike[str], output: str | os.PathLike[str]
) -> BoundaryProvenance:
    """Build from UTF-8 JSONL and replace the destination after a successful build."""
    corpus_path = Path(corpus)
    output_path = Path(output)
    temporary: Path | None = None
    try:
        if corpus_path.resolve() == output_path.resolve():
            raise BoundaryContextError("Corpus and index must use distinct paths")
        with tempfile.NamedTemporaryFile(
            prefix=f".{output_path.name}.",
            suffix=".tmp",
            dir=output_path.parent,
            delete=False,
        ) as placeholder:
            temporary = Path(placeholder.name)
        with closing(sqlite3.connect(temporary)) as connection:
            provenance = _populate(corpus_path, connection)
        temporary.replace(output_path)
    except (OSError, sqlite3.Error) as exc:
        raise BoundaryContextError(
            f"Cannot build boundary context index {output_path}: {exc}"
        ) from exc
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return provenance
