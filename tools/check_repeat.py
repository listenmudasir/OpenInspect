"""Compare two qualified studies in the same environment, ignoring only observed timing fields."""

import json
from pathlib import Path
import argparse


def without_timings(pairs):
    return {k: v for k, v in pairs if k not in {"p95_ms", "read_and_score_p95_ms"}}


def compare(left, right):
    def summary(folder):
        return json.loads(
            (folder / "results.json").read_bytes(), object_pairs_hook=without_timings
        )

    if summary(left) != summary(right):
        raise ValueError("Study results differ beyond measured timings")
    for name in ("runner/parameters.npz", "runner/recipe.json", "runner.zip"):
        if (left / name).read_bytes() != (right / name).read_bytes():
            raise ValueError(f"Non-reproducible export: {name}")
    print("Identical non-timing results and byte-identical exports")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("left", type=Path)
    parser.add_argument("right", type=Path)
    args = parser.parse_args()
    compare(args.left, args.right)
