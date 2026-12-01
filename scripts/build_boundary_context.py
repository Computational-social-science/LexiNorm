"""Build a LexiNorm boundary context index from a UTF-8 JSONL corpus."""

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--corpus",
        type=Path,
        required=True,
        help="UTF-8 JSONL with string id and text fields",
    )
    parser.add_argument(
        "--output", type=Path, required=True, help="Destination SQLite file"
    )
    args = parser.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    from spelling_checker.boundary_context import (
        BoundaryContextError,
        build_boundary_context,
    )

    try:
        provenance = build_boundary_context(args.corpus, args.output)
    except BoundaryContextError as exc:
        parser.exit(1, f"{parser.prog}: {exc}\n")
    print(json.dumps(asdict(provenance), sort_keys=True))


if __name__ == "__main__":
    main()
