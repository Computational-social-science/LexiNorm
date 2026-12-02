"""Audit closed-to-open spelling transitions in the ancestry of a pinned Git tip."""

import os
import re
import subprocess
import time
from pathlib import Path


def scan_split_history(
    repo, tip, left, right, *, max_open_commits=512, deadline_seconds=60
):
    """Check for a removed closed and added open form on one reachable parent edge.

    The two changed lines can occur in different files. Such an edge is evidence
    of a possible split, since a diff cannot always identify a corresponding
    occurrence. The search uses ASCII words and one literal space.
    """
    if not re.fullmatch(r"[a-f0-9]{40}|[a-f0-9]{64}", tip):
        raise ValueError("Expected a complete pinned Git object ID")
    if not all(re.fullmatch(r"[a-z]+", part) for part in (left, right)):
        raise ValueError("Expected two lowercase ASCII word components")
    if max_open_commits < 1 or deadline_seconds <= 0:
        raise ValueError("Expected a positive history budget")

    deadline = time.monotonic() + deadline_seconds
    repository = Path(repo).resolve().as_posix()
    env = dict(os.environ, LC_ALL="C", GIT_NO_LAZY_FETCH="1", GIT_GRAFT_FILE=os.devnull)
    base = [
        "git",
        "-C",
        repository,
        "-c",
        f"safe.directory={repository}",
        "--no-replace-objects",
    ]

    def git(*args):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        return subprocess.run(
            [*base, *args],
            env=env,
            timeout=remaining,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        ).stdout

    receipt = {
        "status": "INDETERMINATE",
        "open_change_commits": 0,
        "reviewed_parent_edges": 0,
        "unrelated_open_edges": 0,
    }
    open_form = f"{left} {right}"
    git_pattern = "".join(
        f"[{char}{char.upper()}]" if char != " " else char for char in open_form
    )
    git_pattern = rf"(^|[^A-Za-z0-9_]){git_pattern}([^A-Za-z0-9_]|$)"
    edge_patterns = [
        re.compile(
            rb"(?<![A-Za-z0-9_])" + spelling.encode() + rb"(?![A-Za-z0-9_])", re.I
        )
        for spelling in (open_form, left + right)
    ]
    open_word, closed_word = edge_patterns
    flags = (
        "--no-renames",
        "--no-ext-diff",
        "--no-textconv",
        "--text",
        "--diff-algorithm=myers",
        "--no-indent-heuristic",
    )
    try:
        if git("rev-parse", "--is-shallow-repository").strip() != b"false":
            return receipt | {"reason": "Shallow repository"}
        if git("cat-file", "-t", tip).strip() != b"commit":
            return receipt | {"reason": "Tip is not a commit"}
        objects = git(
            "rev-list", "--objects", "--no-object-names", "--missing=print", tip
        )
        if re.search(rb"^\?", objects, re.M):
            return receipt | {"reason": "Missing reachable Git objects"}
        log = git(
            "log",
            tip,
            "--full-history",
            "--min-parents=1",
            "--diff-merges=separate",
            *flags,
            f"-G{git_pattern}",
            "--format=%H",
            "--no-patch",
        )
        commits = list(dict.fromkeys(log.decode("ascii").split()))
        receipt["open_change_commits"] = len(commits)
        if len(commits) > max_open_commits:
            return receipt | {"reason": "Open-form commit budget exhausted"}
        for child in commits:
            # Reading the commit header gives every native parent, including
            # merge parents whose trees agree with the merge for this term.
            raw = git("cat-file", "-p", child)
            for entry in raw.split(b"\n\n", 1)[0].splitlines():
                if not entry.startswith(b"parent "):
                    continue
                parent = entry[7:].decode("ascii")
                patch = git(
                    "diff-tree",
                    "-r",
                    "-p",
                    "-U0",
                    "--no-color",
                    "--no-commit-id",
                    *flags,
                    parent,
                    child,
                    "--",
                )
                added_open, removed_closed = _changed_forms(
                    patch, open_word, closed_word
                )
                receipt["reviewed_parent_edges"] += 1
                if added_open and removed_closed:
                    return receipt | {
                        "status": "POSSIBLE_SPLIT",
                        "witness": {"parent": parent, "child": child},
                    }
                if added_open:
                    receipt["unrelated_open_edges"] += 1
    except (TimeoutError, subprocess.TimeoutExpired):
        return receipt | {"reason": "History time budget exhausted"}
    except (OSError, subprocess.CalledProcessError):
        return receipt | {"reason": "Git history could not be read"}
    return receipt | {"status": "NO_OBSERVED_SPLIT"}


def _changed_forms(patch, open_word, closed_word):
    added_open = removed_closed = False
    in_hunk = False
    for line in patch.split(b"\n"):
        if line.startswith(b"diff --git "):
            in_hunk = False
        elif line.startswith(b"@@ "):
            in_hunk = True
        elif in_hunk and line.startswith(b"+"):
            added_open |= bool(open_word.search(line[1:]))
        elif in_hunk and line.startswith(b"-"):
            removed_closed |= bool(closed_word.search(line[1:]))
    return added_open, removed_closed
