"""Witness pre-arbitration candidates inside a normal correct_text call."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from lexinorm_acl_assessment import inputs
from lexinorm_software_context import FLAGS, validate_environment

from spelling_checker.checker import SpellingChecker

PRIOR_SHA = "abf44dbe67e8b7ae5f84480ffb1a5a471e5ecd4b5ae847b39eea3e9f2c1fcecf"


class RecordingChecker(SpellingChecker):
    def _eligible_joins(self, text, protected):
        for item in super()._eligible_joins(text, protected):
            self.seen.append(item)
            yield item

    def _eligible_splits(self, text, protected):
        for item in super()._eligible_splits(text, protected):
            self.seen.append(item)
            yield item


def check_stream(text, observed, proposed):
    # Compare the native replacement's space pattern and the original letters
    # separately, so case-preserving projection cannot hide missing edits.
    def signature(start, end, value):
        return start, end, tuple(i for i, char in enumerate(value) if char == " ")

    for start, end, replacement in observed:
        if (
            replacement.replace(" ", "").lower()
            != text[start:end].replace(" ", "").lower()
        ):
            raise ValueError("Native candidate changes letters")
    for start, end, replacement in proposed:
        if replacement.replace(" ", "") != text[start:end].replace(" ", ""):
            raise ValueError("Projected candidate changes original characters")
    if Counter(signature(*edit) for edit in observed) != Counter(
        signature(*edit) for edit in proposed
    ):
        raise ValueError(
            "Published study trace differs from the native pre-arbitration stream"
        )


def audit(acl_dir, data_dir, prior_path, trace_path):
    rows = inputs(acl_dir)
    prior_bytes = prior_path.read_bytes()
    if hashlib.sha256(prior_bytes).hexdigest() != PRIOR_SHA:
        raise ValueError("Unexpected factorial development trace")
    prior = json.loads(prior_bytes)["rows"]
    trace_bytes = trace_path.read_bytes()
    traced = json.loads(trace_bytes)["rows"]
    validate_environment(data_dir)
    checker = RecordingChecker(data_dir, split_policy="unique", **FLAGS)
    sides = proposals = 0
    for i, ((corrupt, clean, group), old, study) in enumerate(
        zip(rows, prior, traced, strict=True)
    ):
        if any(r["index"] != i or r["source"] != group for r in (old, study)):
            raise ValueError("Incorrect row lineage")
        for key, text in (("corrupt", corrupt), ("clean", clean)):
            checker.seen = []
            output = checker.correct_text(text)
            if old[key]["input"] != text or output != old[key]["combined"]:
                raise ValueError(
                    "Instrumented production output disagrees with the original"
                )
            check_stream(text, checker.seen, study[key]["raw"])
            sides += 1
            proposals += len(checker.seen)
    return {
        "sides": sides,
        "proposals": proposals,
        "prior_sha256": PRIOR_SHA,
        "trace_sha256": hashlib.sha256(trace_bytes).hexdigest(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("acl-dir", "data-dir", "prior-trace", "trace"):
        parser.add_argument("--" + key, type=Path, required=True)
    args = parser.parse_args()
    print(
        json.dumps(
            audit(args.acl_dir, args.data_dir, args.prior_trace, args.trace),
            sort_keys=True,
        )
    )
