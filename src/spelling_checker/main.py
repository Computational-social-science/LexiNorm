"""Command-line entry point for spelling correction."""

import argparse
import sys
from pathlib import Path
from typing import Optional, Sequence

# Preserve direct invocation from an uninstalled source checkout.
if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "spelling_checker"

from . import DictionaryError, IntelligentChecker, SpellingChecker
from .boundary_context import BoundaryContextError
from .checker import SPLIT_POLICIES

DEMO = ("Goverment", "offical", "thw", "United Stats", "High Scool", "using iPhone")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Correct English spelling.")
    parser.add_argument("--mode", choices=("basic", "intelligent"), default="basic")
    parser.add_argument(
        "--data-dir",
        type=Path,
        help=(
            "directory containing custom dictionaries "
            "(overrides LEXINORM_DATA_DIR and SPELLING_DATA_DIR)"
        ),
    )
    parser.add_argument(
        "--experimental-join",
        action="store_true",
        help="try conservative two-word joins with custom dictionaries in basic mode",
    )
    parser.add_argument(
        "--experimental-split",
        action="store_true",
        help="try conservative two-word splits with a custom dictionary in basic mode",
    )
    parser.add_argument(
        "--split-policy",
        choices=SPLIT_POLICIES,
        default="unique",
        help="choose how experimental splits are restricted (default: %(default)s)",
    )
    parser.add_argument(
        "--context-index",
        type=Path,
        help="path to the local evidence index for --split-policy context-guard",
    )
    parser.add_argument("text", nargs="*", help="text to correct")
    args = parser.parse_args(argv)
    if args.experimental_join and args.mode != "basic":
        parser.error("--experimental-join requires --mode basic")
    if args.experimental_split and args.mode != "basic":
        parser.error("--experimental-split requires --mode basic")
    if args.split_policy != "unique" and not args.experimental_split:
        parser.error("non-default --split-policy requires --experimental-split")
    if args.split_policy == "context-guard" and args.context_index is None:
        parser.error("--split-policy context-guard requires --context-index")
    if args.context_index is not None and args.split_policy != "context-guard":
        parser.error("--context-index requires --split-policy context-guard")
    try:
        checker: SpellingChecker
        if args.mode == "intelligent":
            intelligent = IntelligentChecker(args.data_dir)
            for name, status in intelligent.feature_status.items():
                print(f"{name}: {status}", file=sys.stderr)
            checker = intelligent
        else:
            checker = SpellingChecker(
                args.data_dir,
                experimental_join=args.experimental_join,
                experimental_split=args.experimental_split,
                split_policy=args.split_policy,
                context_index=args.context_index,
            )
        if args.text:
            print(checker.correct_text(" ".join(args.text)))
        elif args.mode == "basic":
            for text in DEMO:
                print(f"{text} -> {checker.correct_text(text)}")
        else:
            while True:
                try:
                    text = input("Enter text (or blank to quit): ")
                except EOFError:
                    break
                if not text.strip():
                    break
                print(checker.correct_text(text))
    except (DictionaryError, BoundaryContextError) as error:
        parser.exit(2, f"spelling-checker: {error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
