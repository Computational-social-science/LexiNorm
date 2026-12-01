"""Audit a boundary in an immutable Git history. No checker or LLM is invoked."""

import argparse
import ast
import calendar
import hashlib
import io
import json
import re
import subprocess
import tokenize
from datetime import datetime, timezone
from pathlib import Path


def git(repo, *args, data=None):
    return subprocess.run(
        [
            "git",
            "-c",
            f"safe.directory={Path(repo).resolve().as_posix()}",
            "-c",
            "core.quotepath=false",
            "--no-replace-objects",
            "-C",
            str(repo),
            *args,
        ],
        input=data,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    ).stdout


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def check(test, message):
    if not test:
        raise ValueError(message)


def immutable(repo, revision):
    check(
        re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", revision),
        "Expected full Git object ID",
    )
    check(
        git(repo, "cat-file", "-t", revision).strip() == b"commit",
        "Expected commit object",
    )


def atomic_edit(before, after):
    if len(after) == len(before) + 1:
        long, short, kind = after, before, "SPLIT"
    elif len(before) == len(after) + 1:
        long, short, kind = before, after, "MERGE"
    else:
        raise ValueError("Not one byte")
    at = next((i for i, (x, y) in enumerate(zip(long, short)) if x != y), -1)
    check(
        0 < at < len(long) - 1
        and long[at : at + 1] == b" "
        and long[:at] + long[at + 1 :] == short
        and long[at - 1 : at].isalpha()
        and long[at + 1 : at + 2].isalpha(),
        "Not one interior ASCII space",
    )
    return kind, at


def prose_kind(path, raw, at):
    text = raw.decode("utf-8")
    pos = len(raw[:at].decode("utf-8"))
    line = text.count("\n", 0, pos)
    col = pos - text.rfind("\n", 0, pos) - 1
    suffix = Path(path).suffix.lower()
    if suffix == ".py":
        tree = ast.parse(text)
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if (
                token.type == tokenize.COMMENT
                and token.start <= (line + 1, col) < token.end
            ):
                if len(re.findall(r"[A-Za-z]+", token.string)) >= 3:
                    return "python-comment"
        byte_col = len(text.split("\n")[line][:col].encode("utf-8"))
        where = (line + 1, byte_col)
        for node in ast.walk(tree):
            candidates = []
            if isinstance(
                node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
            ):
                if node.body and isinstance(node.body[0], ast.Expr):
                    candidates.append(("python-docstring", node.body[0].value))
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                candidates.extend(
                    ("python-exception-message", arg) for arg in node.exc.args[:1]
                )
            for kind, value in candidates:
                if isinstance(value, ast.Constant) and isinstance(value.value, str):
                    if (
                        (value.lineno, value.col_offset)
                        <= where
                        < (value.end_lineno, value.end_col_offset)
                    ):
                        return kind
        return None
    if suffix in (".md", ".markdown"):
        from markdown_it import MarkdownIt

        blocks = MarkdownIt("commonmark").parse(text)
        for prev, block in zip(blocks, blocks[1:]):
            if (
                prev.type == "paragraph_open"
                and block.type == "inline"
                and block.map
                and block.map[0] <= line < block.map[1]
                and all(
                    t.type in ("text", "softbreak", "hardbreak") for t in block.children
                )
            ):
                return "markdown-paragraph"
    elif suffix == ".rst":
        from docutils import nodes
        from docutils.core import publish_doctree

        tree = publish_doctree(
            text,
            settings_overrides={
                "file_insertion_enabled": False,
                "raw_enabled": False,
                "warning_stream": io.StringIO(),
                "halt_level": 6,
            },
        )
        for para in tree.findall(nodes.paragraph):
            body = para.rawsource
            if (
                body
                and all(isinstance(c, nodes.Text) for c in para.children)
                and text.count(body) == 1
                and text.index(body) <= pos < text.index(body) + len(body)
            ):
                return "rst-paragraph"
    return None


def survival(repo, child, tip, path, anchor):
    immutable(repo, tip)
    chain = git(repo, "rev-list", "--first-parent", tip).decode().splitlines()
    check(child in chain, "Not on frozen first-parent history")
    subsequent = list(reversed(chain[: chain.index(child)]))
    times = [int(git(repo, "show", "-s", "--format=%ct", rev)) for rev in (child, tip)]
    start, end = (datetime.fromtimestamp(t, timezone.utc) for t in times)
    month0 = start.month - 1 + 6
    year, month = start.year + month0 // 12, month0 % 12 + 1
    enough_time = end >= start.replace(
        year=year, month=month, day=min(start.day, calendar.monthrange(year, month)[1])
    )
    requests = "".join(f"{rev}:{path}\n" for rev in [child, *subsequent]).encode()
    blobs = git(
        repo, "cat-file", "--batch-check=%(objectname) %(objecttype)", data=requests
    ).splitlines()
    check(len(blobs) == 1 + len(subsequent), "Incomplete path history")
    check(all(b.endswith(b" blob") for b in blobs), "File disappeared or moved")
    versions = {b.split()[0] for b in blobs}
    for oid in versions:
        contents = git(repo, "cat-file", "blob", oid.decode())
        check(
            contents.splitlines().count(anchor) == 1,
            "Corrected line ceased to be uniquely present",
        )
    return {
        "subsequent_commits": len(subsequent),
        "distinct_blobs": len(versions),
        "six_calendar_months": enough_time,
        "qualified": len(subsequent) >= 20 or enough_time,
    }


def repair(repo, child, tip):
    immutable(repo, child)
    parents = git(repo, "cat-file", "-p", child).split(b"\n\n", 1)[0].splitlines()
    parents = [r[7:].decode() for r in parents if r.startswith(b"parent ")]
    check(len(parents) == 1, "Expected one original parent")
    parent = parents[0]
    raw = git(
        repo,
        "diff-tree",
        "-r",
        "--raw",
        "-z",
        "--no-renames",
        "--no-abbrev",
        parent,
        child,
    )
    fields = raw.split(b"\0")
    check(
        len(fields) == 3 and not fields[2], "Commit changes multiple paths or no path"
    )
    meta, name = fields[:2]
    a, b, old, new, status = meta[1:].split()
    check(
        a in (b"100644", b"100755") and a == b and status == b"M",
        "File addition, rename or mode changed",
    )
    path = name.decode()
    before, after = (git(repo, "cat-file", "blob", oid.decode()) for oid in (old, new))
    kind, offset = atomic_edit(before, after)
    syntax = prose_kind(path, before, offset)
    check(
        syntax and syntax == prose_kind(path, after, offset),
        "Unsupported or non-prose focal position",
    )
    line = after[:offset].count(b"\n")
    check(
        b"\r" not in after.replace(b"\r\n", b"") and b"\x00" not in after,
        "Unsupported line encoding",
    )
    anchor = after.split(b"\n")[line].removesuffix(b"\r")
    return {
        "direction": kind,
        "parent": parent,
        "child": child,
        "tip": tip,
        "path": path,
        "line": line + 1,
        "byte_offset": offset,
        "syntax": syntax,
        "parent_blob_sha256": sha(before),
        "child_blob_sha256": sha(after),
        "line_sha256": sha(anchor),
        "survival": survival(repo, child, tip, path, anchor),
    }


def keep(repo, tip, path, line, left, right, dictionary):
    immutable(repo, tip)
    check(
        git(repo, "rev-parse", "--is-shallow-repository").strip() == b"false",
        "Incomplete ancestry for KEEP",
    )
    check(
        all(re.fullmatch("[a-z]+", s) for s in (left, right)),
        "Expected lowercase word components",
    )
    vocab = dictionary.read_bytes()
    words = {
        r.rpartition(b"|")[0]
        for r in vocab.splitlines()
        if r.rpartition(b"|")[2].isdigit()
    }
    check(
        all(p.encode() in words for p in (left, right)),
        "Components absent from custom vocabulary",
    )
    raw = git(repo, "show", f"{tip}:{path}")
    lines = raw.splitlines(keepends=True)
    check(1 <= line <= len(lines), "Invalid original line number")
    joined = (left + right).encode()
    positions = list(
        re.finditer(
            rb"(?<![A-Za-z0-9_])" + joined + rb"(?![A-Za-z0-9_])", lines[line - 1]
        )
    )
    check(len(positions) == 1, "Closed candidate missing or ambiguous on line")
    at = sum(map(len, lines[: line - 1])) + positions[0].start() + len(left)
    syntax = prose_kind(path, raw, at)
    check(syntax, "KEEP occurrence is outside supported prose")
    # Every added or deleted matching text line, including root diffs and each merge parent.
    alternate = " ".join(
        "".join(f"[{letter}{letter.upper()}]" for letter in part)
        for part in (left, right)
    )
    pattern = f"(^|[^[:alnum:]_]){alternate}([^[:alnum:]_]|$)"
    log = git(
        repo,
        "log",
        tip,
        "--full-history",
        "--root",
        "-m",
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--text",
        "--regexp-ignore-case",
        "-i",
        "-G" + pattern,
        "--format=%H",
        "-s",
    )
    check(not log.strip(), "Alternate open spelling occurs in reachable history")
    return {
        "direction": "KEEP",
        "tip": tip,
        "path": path,
        "line": line,
        "byte_offset": at,
        "syntax": syntax,
        "file_sha256": sha(raw),
        "dictionary_sha256": sha(vocab),
        "reachable_commits": int(git(repo, "rev-list", "--count", tip)),
        "closed": left + right,
        "parts": [left, right],
        "observed_open_form_commits": 0,
    }


def tested_push(repository, revision, run, job):
    """Classify one observed Actions run/job pair. Availability and opposing runs are recorded separately."""
    full = repository.lower()
    if (
        run.get("event") != "push"
        or run.get("head_sha") != revision
        or job.get("head_sha") != revision
        or job.get("run_id") != run.get("id")
        or not isinstance(run.get("id"), int)
        or run.get("head_repository", {}).get("full_name", "").lower() != full
        or run.get("repository", {}).get("full_name", "").lower() != full
        or run.get("status") != "completed"
        or job.get("status") != "completed"
        or run.get("conclusion") != "success"
        or job.get("conclusion") != "success"
    ):
        return []
    test = re.compile(
        r"\b(?:pytest|tox|nox|unittest|tests?|testing|compile|compilation)\b|\b(?:go|cargo|cmake) build\b",
        re.I,
    )
    preparatory = re.compile(
        r"\b(?:setup|set up|install|prepare|publish|cache|download|upload|report|coverage report|skip|results?|dependencies)\b",
        re.I,
    )
    return [
        s["name"]
        for s in job.get("steps", [])
        if s.get("conclusion") == "success"
        and s.get("status") == "completed"
        and test.search(s["name"])
        and not preparatory.search(s["name"])
    ]


def ci(repository, revision, run_json, jobs_json):
    """Replay one captured official workflow run and its jobs response."""
    raw_run, raw_jobs = run_json.read_bytes(), jobs_json.read_bytes()
    run, jobs = json.loads(raw_run), json.loads(raw_jobs)["jobs"]
    passing = []
    for job in jobs:
        names = tested_push(repository, revision, run, job)
        if names:
            passing.append(
                {
                    "id": job["id"],
                    "job": job["name"],
                    "url": job["html_url"],
                    "steps": names,
                }
            )
    return {
        "tested_push_observed": bool(passing),
        "jobs": passing,
        "run_id": run["id"],
        "revision": revision,
        "run_sha256": sha(raw_run),
        "jobs_sha256": sha(raw_jobs),
        "boundary_sensitive_test": "UNMEASURED",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_subparsers(dest="command", required=True)
    fix = action.add_parser("repair")
    fixed = action.add_parser("keep")
    for sub in (fix, fixed):
        sub.add_argument("--repo", required=True, type=Path)
        sub.add_argument("--tip", required=True)
    fix.add_argument("--child", required=True)
    for name in ("path", "left", "right"):
        fixed.add_argument("--" + name, required=True)
    fixed.add_argument("--line", required=True, type=int)
    fixed.add_argument("--dictionary", required=True, type=Path)
    receipt = action.add_parser("ci")
    receipt.add_argument("--repository", required=True)
    receipt.add_argument("--revision", required=True)
    receipt.add_argument("--run-json", type=Path, required=True)
    receipt.add_argument("--jobs-json", type=Path, required=True)
    args = vars(parser.parse_args())
    op = args.pop("command")
    try:
        result = {"repair": repair, "keep": keep, "ci": ci}[op](**args)
    except (
        ValueError,
        OSError,
        subprocess.CalledProcessError,
        SyntaxError,
        ImportError,
        KeyError,
    ) as exc:
        parser.exit(2, f"Unverified: {exc}\n")
    print(json.dumps(result, indent=2))
    return (
        0
        if result.get("survival", {}).get("qualified", True)
        and result.get("tested_push_observed", True)
        else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
