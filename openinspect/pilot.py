"""Reconcile a teaching station batch with a capture plan and independent QA labels."""

import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re

from .search import clopper_pearson_lower, clopper_pearson_upper


def indexed(path, fields):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != fields:
            raise ValueError(f"Expected {','.join(fields)}")
        output = {}
        for row in reader:
            if None in row or any(not v or not v.strip() for v in row.values()):
                raise ValueError("Missing field in " + path.name)
            key = row[fields[0]]
            if key in output:
                raise ValueError("Repeated ID in " + path.name)
            output[key] = row
        if not output:
            raise ValueError("Empty " + path.name)
        return output


def reconcile(records, plan, truth):
    """First planned view per serial is primary. Extra views measure decision flips."""
    roster = indexed(plan, ["source", "part", "lot"])
    qa = indexed(truth, ["part", "truth", "family", "reviewer"])
    if {r["part"] for r in roster.values()} != set(qa):
        raise ValueError("QA must cover exactly the planned parts")
    if {r["truth"] for r in qa.values()} != {"good", "defect"}:
        raise ValueError("Expected good and defect labels")
    calls = {}
    models = set()
    hashes = set()
    thresholds = set()
    for raw in records.read_text(encoding="utf8").splitlines():
        r = json.loads(raw)
        if r["source"] in calls or r["source"] not in roster:
            raise ValueError("Duplicate or unplanned source")
        if not re.fullmatch("[a-f0-9]{64}", r["model"]):
            raise ValueError("Bad model ID")
        models.add(r["model"])
        if r["status"] != "ERROR":
            if (
                not math.isfinite(r["score"])
                or not math.isfinite(r["threshold"])
                or r["status"]
                != ("REVIEW" if r["score"] > r["threshold"] else "NO_SIGNAL")
            ):
                raise ValueError("Inconsistent score or call")
            thresholds.add(r["threshold"])
            if not re.fullmatch("[a-f0-9]{64}", r["sha256"]) or r["sha256"] in hashes:
                raise ValueError("Invalid or repeated capture")
            hashes.add(r["sha256"])
        calls[r["source"]] = r["status"]
    if len(models) != 1 or len(thresholds) > 1:
        raise ValueError("Require one frozen model")
    grouped = {}
    lots = {}
    for key, item in roster.items():
        part = item["part"]
        if lots.setdefault(part, item["lot"]) != item["lot"]:
            raise ValueError("Part spans lots")
        grouped.setdefault(part, []).append(calls.get(key, "MISSING"))
    missing = sorted(set(roster) - set(calls))
    errors = sorted(k for k, v in calls.items() if v == "ERROR")
    flips = []
    repeated = 0
    tp = fp = bad = good = 0
    families = {}
    for part, statuses in grouped.items():
        flag = statuses[0] == "REVIEW"
        if qa[part]["truth"] == "defect":
            bad += 1
            tp += flag
            per = families.setdefault(qa[part]["family"], dict(flagged=0, total=0))
            per["flagged"] += flag
            per["total"] += 1
        else:
            good += 1
            fp += flag
        valid = [s for s in statuses if s in ("NO_SIGNAL", "REVIEW")]
        if len(valid) > 1:
            repeated += 1
            if len(set(valid)) > 1:
                flips.append(part)
    incomplete = bool(missing or errors)
    return dict(
        status="INCOMPLETE" if incomplete else "SHADOW_ONLY",
        model=next(iter(models)),
        planned=len(roster),
        parts=len(qa),
        lots=sorted(set(lots.values())),
        missing=missing,
        errors=errors,
        repeat_parts=repeated,
        flipped_parts=flips,
        first_view=dict(
            defects=bad,
            flagged_defects=tp,
            good=good,
            good_flagged=fp,
            recall_lower_95=None if incomplete else clopper_pearson_lower(tp, bad),
            false_call_upper_95=None if incomplete else clopper_pearson_upper(fp, good),
            families=families,
        ),
        inputs_sha256={
            k: sha256(p.read_bytes()).hexdigest()
            for k, p in (("records", records), ("plan", plan), ("truth", truth))
        },
    )


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("records", "plan", "truth"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    try:
        result = reconcile(**vars(args))
        print(json.dumps(result, indent=2, allow_nan=False))
        return int(result["status"] == "INCOMPLETE")
    except (KeyError, TypeError, ValueError, OSError, csv.Error) as e:
        cli.exit(1, f"Cannot audit pilot: {e}\n")


if __name__ == "__main__":
    raise SystemExit(main())
