"""Fit on normal views and compare three locked responses on real VisA images."""

import argparse
import csv
import json
from hashlib import sha256
from pathlib import Path
from time import perf_counter
import cv2
import numpy as np

from openinspect.teach import METHODS, VERSION, calibrate, cutoff, decode, evaluate, fit
from openinspect.search import clopper_pearson_lower, clopper_pearson_upper

ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "teach-v1"


def write(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf8")


def run(data, masks, out):
    out.mkdir(parents=True, exist_ok=False)
    cv2.setNumThreads(1)
    with (data / "groups.csv").open() as f:
        groups = {r["image"]: r["group"] for r in csv.DictReader(f)}
    teaching = sorted((data / "fit/good").iterdir())[:24]
    cal = sorted((data / "validation/good").iterdir())
    tests = [
        p
        for label in ["good", "defect"]
        for p in sorted((data / "test" / label).iterdir())
    ]
    roster = {}
    seen = set()
    for path in teaching + cal + tests:
        key = path.relative_to(data).as_posix()
        group = groups[key]
        digest = sha256(path.read_bytes()).hexdigest()
        if group in seen or digest in seen:
            raise ValueError("Repeated capture or group")
        seen.update([group, digest])
        roster[key] = [group, digest]
    model = fit([decode(p.read_bytes()) for p in teaching])
    calibrate(model, (decode(p.read_bytes()) for p in cal))
    write(
        out / "lock.json",
        dict(
            version=VERSION,
            opencv=cv2.__version__,
            numpy=np.__version__,
            roster=roster,
            rect=model["rect"],
            thresholds=model["thresholds"],
            primary="multiscale",
            calibration=model["calibration"],
            alpha=model["alpha"],
        ),
    )
    records = []
    for path in tests:
        key = path.relative_to(data).as_posix()
        record = dict(image=key)
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != roster[key][1]:
            raise ValueError("Input changed")
        start = perf_counter()
        try:
            answers, _, _, quality, _ = evaluate(model, decode(raw))
        except (ValueError, cv2.error) as exc:
            record["error"] = str(exc)
        else:
            record.update(methods=answers, quality=quality)
        record["decode_score_ms"] = 1000 * (perf_counter() - start)
        if path.parent.name == "defect":
            mask_path = (masks / key).with_suffix(".png")
            mask = cv2.imread(str(mask_path), 0)
            if mask is None or mask.shape != model["shape"][:2] or not mask.any():
                raise ValueError("Missing or invalid mask")
            record["mask_sha256"] = sha256(mask_path.read_bytes()).hexdigest()
            for row in record.get("methods", {}).values():
                x, y = row["capture_peak"]
                row["inside"] = bool(mask[y, x])
        records.append(record)
    write(out / "test.json", records)
    print(data.name, audit(out), flush=True)


def audit(folder):
    lock = json.loads((folder / "lock.json").read_text())
    records = json.loads((folder / "test.json").read_text())
    roster = lock["roster"]
    keys = [k for k in roster if k.startswith("test/")]
    if keys != [r["image"] for r in records] or any(
        len({v[i] for v in roster.values()}) != len(roster) for i in (0, 1)
    ):
        raise ValueError("Invalid test roster")
    if (
        lock["primary"] != "multiscale"
        or lock["alpha"] != 0.05
        or len(lock["calibration"]) != 50
        or sum(k.startswith("fit/good/") for k in roster) != 24
        or sum(k.startswith("validation/good/") for k in roster) != 50
        or len(roster) != 74 + len(keys)
    ):
        raise ValueError("Unexpected teaching or calibration cohort")
    summary = {}
    for name in METHODS:
        t = cutoff([r[name] for r in lock["calibration"]], lock["alpha"])
        if t != lock["thresholds"][name]:
            raise ValueError("Invalid cutoff")
        tp = fp = errors = localized = bad = good = 0
        for r in records:
            defect = r["image"].startswith("test/defect/")
            bad += defect
            good += not defect
            if "error" in r:
                if "methods" in r:
                    raise ValueError("Error counted as scored")
                errors += 1
                continue
            row = r["methods"][name]
            flag = row["score"] > t
            if (
                row["threshold"] != t
                or row["status"] != ("REVIEW" if flag else "NO_SIGNAL")
                or not np.isfinite(row["score"])
            ):
                raise ValueError("Invalid call")
            tp += flag and defect
            fp += flag and not defect
            localized += flag and defect and row["inside"]
        summary[name] = dict(
            tp=tp,
            defects=bad,
            fp=fp,
            good=good,
            errors=errors,
            localized=localized,
            lower=round(clopper_pearson_lower(tp, bad), 4),
            upper=round(clopper_pearson_upper(fp, good), 4),
            p95=round(
                float(np.percentile([r["decode_score_ms"] for r in records], 95)), 2
            ),
        )
    return summary


def table(root):
    lines = [
        "# Good-only PCB inspection",
        "",
        "[Protocol, scope and limitations](README.md) · [Local application](../../docs/teach.md)",
        "",
        "| Product | Method | Defects flagged | Good flagged | Errors | Peak hits | Recall lower | False-call upper | Shared p95 (ms) |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    count = 0
    for name in ("pcb1", "pcb2", "pcb3", "pcb4"):
        result = audit(root / name)
        for method, m in result.items():
            lines.append(
                f"| [{name}]({name}/test.json) | [{method}]({name}/lock.json) | {m['tp']}/{m['defects']} | {m['fp']}/{m['good']} | {m['errors']} | {m['localized']}/{m['defects']} | {m['lower']:.1%} | {m['upper']:.1%} | {m['p95']:.2f} |"
            )
        count += m["good"] + m["defects"]
    if count != 402:
        raise ValueError("Incorrect validation population")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--study", nargs=3, type=Path, metavar=("DATA", "MASKS", "OUT"))
    cli.add_argument("--write", action="store_true")
    args = cli.parse_args()
    if args.study:
        run(*args.study)
    else:
        generated = table(ROOT)
        path = ROOT / "scores.md"
        if args.write:
            path.write_text(generated, encoding="utf8")
        elif generated != path.read_text(encoding="utf8"):
            raise ValueError("Stale scores")
        print("Verified 402 PCB records and three cutoffs per product")
