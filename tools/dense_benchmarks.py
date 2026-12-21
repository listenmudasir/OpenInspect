"""Verify archived decisions, paired rosters and the dense study scorecard."""

import argparse
import json
from pathlib import Path
from openinspect.compare import audit, read_csv
from openinspect.localize import hashfile

ROOT = Path(__file__).resolve().parents[1] / "benchmarks/dense-v1"
STUDIES = ["pcb1", "pcb2", "pcb3", "pcb4", "tiles", "capsules"]


def scorecard():
    rows = [
        "# Locked operating points",
        "",
        "[Evaluation protocol and interpretation](README.md) · [Run on your own data](../../docs/localize.md)",
        "",
        "Every row uses the cutoff set on calibration data. Test false-call rates can exceed the calibration budget. Point hits count flagged images with the highest response inside a nonempty annotation. IoU averages over all annotated defects, including misses. Times are archived p95 read, decode and score measurements in milliseconds.",
        "",
        "| Set | Method | Defects flagged | Good flagged | AUROC | Point hits | Mean IoU | p95 ms |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    comparison = [
        "",
        "## Which defects change hands?",
        "",
        "Each pair below uses the same defective test captures. Mask-only and other-only count disagreements. Both and neither count agreements. Higher detection can coexist with more false calls. Inspect both tables before interpreting the difference.",
        "",
        "| Set | Other method | Mask-only | Other-only | Both | Neither |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    total = 0
    for name in STUDIES:
        folder = ROOT / name
        result = audit(folder)
        if result["primary"] != "masked" or result["status"] != "HOLD":
            raise ValueError(f"Unexpected primary or qualification status: {name}")
        stored = json.loads((folder / "replay.json").read_text())
        if stored["errors"] or stored["study_id"] != hashfile(folder / "locked.json"):
            raise ValueError(f"Replay failed: {name}")
        for method, record in result["comparisons"].items():
            t = record["metrics"]
            good = t["tn"] + t["fp"]
            defects = t["tp"] + t["fn"]
            total += good + defects
            iou = f"{t['mean_iou']:.3f}" if "mean_iou" in t else "—"
            rows.append(
                f"| [{name}]({name}/test.csv) | [{method}]({name}/results.json) | {t['tp']}/{defects} | {t['fp']}/{good} | {t['auroc']:.3f} | {t['localized_reviews']}/{t['masks']} | {iou} | {t['read_and_score_p95_ms']:.2f} |"
            )
            if method == "masked":
                if stored["counts"] != {
                    "REVIEW": t["tp"] + t["fp"],
                    "NO_SIGNAL": t["tn"] + t["fn"],
                    "ERROR": 0,
                }:
                    raise ValueError("Wrong replay totals")
            else:
                p = record["paired"]["defect"]
                comparison.append(
                    f"| {name} | {method} | {p['primary_only']} | {p['baseline_only']} | {p['both']} | {p['neither']} |"
                )
        # The original group assignments must also agree across the three splits.
        manifest = json.loads((folder / "manifest.json").read_text())
        groups = {}
        for file, (_, _, group) in manifest.items():
            split = file.split("/")[0]
            if groups.setdefault(group, split) != split:
                raise ValueError("Group leakage in archive")
        for file in ("training.csv", "calibration.csv", "test.csv"):
            for row in read_csv(folder / file):
                if manifest[row["image"]][2] != row["group"]:
                    raise ValueError("Group mismatch")
    if total != 3 * (402 + 81 + 80):
        raise ValueError(f"Unexpected comparison size: {total}")
    return "\n".join(rows + comparison) + "\n"


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--write", action="store_true")
    table = scorecard()
    path = ROOT / "scorecard.md"
    if cli.parse_args().write:
        path.write_text(table, encoding="utf8")
    elif path.read_text(encoding="utf8") != table:
        raise ValueError("Stale dense scorecard")
    print("Verified six archived comparisons, 1,689 decisions and 563 replay counts")
