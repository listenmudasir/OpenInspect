"""Audit paired study records and translate errors into a user-defined workload."""

import argparse
import csv
import json
import math
from pathlib import Path

from .localize import hashfile, summarize
from .search import failures, qualification_failures, tune


def rows_by_method(path, lock, test):
    methods = {name: [] for name in lock["methods"]}
    seen = {name: set() for name in methods}
    for row in read_csv(path):
        name = row["method"]
        key = (row["image"], row["group"], row["truth"])
        if row["truth"] not in ("good", "defect") or row["image"] in seen[name]:
            raise ValueError(f"Duplicate or invalid record {key}")
        seen[name].add(row["image"])
        for col in ("score", "threshold", "read_and_score_ms"):
            row[col] = float(row[col])
            if not math.isfinite(row[col]):
                raise ValueError("Nonfinite metric")
        if (
            row["threshold"] != lock["methods"][name]["threshold"]
            or row["read_and_score_ms"] < 0
        ):
            raise ValueError("Threshold or timing mismatch")
        if test:
            decision = "REVIEW" if row["score"] > row["threshold"] else "NO_SIGNAL"
            if row["decision"] != decision:
                raise ValueError("Incorrect decision")
            for col in ("family", "peak_hit", "iou"):
                if not row.get(col):
                    row.pop(col, None)
            if "peak_hit" in row:
                if row["peak_hit"] not in ("True", "False"):
                    raise ValueError("Invalid hit")
                row["peak_hit"] = row["peak_hit"] == "True"
                if row["peak_hit"] and decision != "REVIEW":
                    raise ValueError("Unflagged peak credited")
            if "iou" in row:
                row["iou"] = float(row["iou"])
                if not 0 <= row["iou"] <= 1:
                    raise ValueError("Invalid IoU")
        methods[name].append(row)
    rosters = [
        [(r["image"], r["group"], r["truth"]) for r in records]
        for records in methods.values()
    ]
    if not rosters[0] or any(roster != rosters[0] for roster in rosters):
        raise ValueError("Methods evaluated different samples")
    if {r[2] for r in rosters[0]} != {"defect", "good"}:
        raise ValueError("Missing class")
    return methods


def read_csv(path):
    with path.open(newline="", encoding="utf-8") as file:
        yield from csv.DictReader(file)


def check_metrics(actual, saved):
    if actual.keys() != saved.keys():
        raise ValueError("Metric sets differ")
    for key, value in actual.items():
        if isinstance(value, float):
            if math.isclose(value, saved[key], rel_tol=1e-9, abs_tol=1e-10):
                continue
        elif value == saved[key]:
            continue
        raise ValueError(f"Metric mismatch: {key}")


def audit(folder):
    lock = json.loads((folder / "locked.json").read_text())
    result = json.loads((folder / "results.json").read_text())
    for name, digest in [
        ("locked.json", result["locked_sha256"]),
        ("test.csv", result["test_sha256"]),
        ("inputs.json", lock["inputs_sha256"]),
        ("training.csv", lock["training_sha256"]),
        ("calibration.csv", lock["calibration_sha256"]),
    ]:
        if hashfile(folder / name) != digest:
            raise ValueError(f"{name} digest mismatch")
    primary = lock["primary"]
    if primary != result["primary"]:
        raise ValueError("Different primary methods")
    limits = lock["limits"]
    cal = rows_by_method(folder / "calibration.csv", lock, False)
    test = rows_by_method(folder / "test.csv", lock, True)
    training = list(read_csv(folder / "training.csv"))
    groups = [
        {r["group"] for r in part} for part in (training, cal[primary], test[primary])
    ]
    if not all(groups) or len(set.union(*groups)) != sum(map(len, groups)):
        raise ValueError("Missing or overlapping training, calibration or test groups")
    manifest = json.loads((folder / "inputs.json").read_text())
    roster = json.loads((folder / "manifest.json").read_text())
    if set(roster) != set(manifest["files"]):
        raise ValueError("Source roster mismatch")
    seen = set()
    for split, rows in [
        ("support", training),
        ("validation", cal[primary]),
        ("test", test[primary]),
    ]:
        for row in rows:
            key = row["image"]
            source = row["source_split"] if split == "support" else split
            if (
                key in seen
                or key not in roster
                or roster[key][2] != row["group"]
                or source
                not in (("fit", "validation") if split == "support" else (split,))
                or not key.startswith(f"{source}/{row['truth']}/")
            ):
                raise ValueError("Inconsistent split, label or group")
            seen.add(key)
    if any(key not in seen and not key.startswith("fit/good/") for key in roster):
        raise ValueError("Incomplete validation or test roster")
    support_masks = {r["image"] for r in training if r["truth"] == "defect"}
    if set(manifest["support_masks"]) != (
        support_masks if primary == "masked" else set()
    ):
        raise ValueError("Support mask roster mismatch")
    if result["test_masks"] and set(result["test_masks"]) != {
        r["image"] for r in test[primary] if r["truth"] == "defect"
    }:
        raise ValueError("Test mask roster mismatch")
    comparisons = {}
    for name, spec in lock["methods"].items():
        threshold = tune(cal[name], limits["max_false"])
        if threshold != spec["threshold"]:
            raise ValueError("Threshold differs from calibration")
        check_metrics(summarize(cal[name], threshold), spec["metrics"])
        if failures(spec["metrics"], limits) != spec["failed"]:
            raise ValueError("Incorrect calibration gate")
        metrics = summarize(test[name], threshold)
        check_metrics(metrics, result["test"][name]["metrics"])
        if qualification_failures(metrics, limits) != result["test"][name]["failed"]:
            raise ValueError("Incorrect test gate")
        # Paired counts preserve whether a baseline finds defects the primary misses.
        paired = {}
        for label in ("good", "defect"):
            pairs = [
                (a["decision"] == "REVIEW", b["decision"] == "REVIEW")
                for a, b in zip(test[primary], test[name])
                if a["truth"] == label
            ]
            paired[label] = {
                "primary_only": pairs.count((True, False)),
                "baseline_only": pairs.count((False, True)),
                "both": pairs.count((True, True)),
                "neither": pairs.count((False, False)),
            }
        comparisons[name] = dict(metrics=metrics, paired=paired)
    status = (
        "HOLD"
        if lock["methods"][primary]["failed"] or result["test"][primary]["failed"]
        else "IMAGE_LIMITS_MET"
    )
    if status != result["status"]:
        raise ValueError("Incorrect study status")
    return dict(status=status, primary=primary, comparisons=comparisons)


def workload(metrics, total, defects):
    """Expected counts if measured class-conditional rates transferred unchanged."""
    if not 0 <= defects <= total or total <= 0:
        raise ValueError("Require 0 <= defects <= positive batch size")
    flagged = metrics["recall"] * defects
    false = (total - defects) * metrics["false_call"]
    return dict(
        missed=defects - flagged,
        unnecessary_reviews=false,
        total_reviews=flagged + false,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("--volume", type=int)
    parser.add_argument("--defects", type=int)
    args = parser.parse_args()
    if (args.volume is None) != (args.defects is None):
        parser.error("Supply --volume and --defects together")
    try:
        result = audit(args.study)
        if args.volume is not None:
            for record in result["comparisons"].values():
                record["hypothetical_counts"] = workload(
                    record["metrics"], args.volume, args.defects
                )
            result["assumptions"] = dict(
                volume=args.volume,
                defects=args.defects,
                transfer="unchanged class-conditional image rates",
            )
        print(json.dumps(result, indent=2, allow_nan=False))
    except (KeyError, TypeError, OSError, ValueError) as exc:
        parser.exit(1, f"Invalid comparison: {exc}\n")


if __name__ == "__main__":
    main()
