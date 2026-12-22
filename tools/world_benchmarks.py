"""Recompute the public foundation comparison from the archived numeric evidence."""

import argparse
from collections import Counter
from hashlib import sha256
import math
from pathlib import Path
import statistics

import numpy as np

from openinspect.foundation import DINO, SIGLIP
from openinspect.world import reader
from openinspect.world_metrics import operating_points

ROOT = Path(__file__).resolve().parents[1] / "benchmarks" / "world-v1"
PRODUCTS = (
    "pcb1",
    "pcb2",
    "pcb3",
    "pcb4",
    "capsules",
    "tiles",
    "candle",
    "cashew",
    "chewinggum",
    "fryum",
)
RUNS = {"joint": PRODUCTS[:8], "visual": PRODUCTS}
PERTURB = ("brightness", "blur", "rotation", "scale")


def consistent(x, y):
    if isinstance(x, dict):
        return x.keys() == y.keys() and all(consistent(v, y[k]) for k, v in x.items())
    if isinstance(x, float):
        return math.isclose(x, y, abs_tol=1e-10)
    return x == y


def verify(path, series):
    cfg = reader(path / "lock.json")
    report = reader(path / "evaluation.json")
    roster = cfg["roster"]
    expected = {DINO[0]: DINO[1]}
    if series == "joint":
        expected[SIGLIP[0]] = SIGLIP[1]
    if (
        cfg["backend"]["models"] != expected
        or cfg["alpha"] != 0.05
        or report["status"] != "SHADOW_ONLY"
    ):
        raise ValueError("Unexpected model, policy or status")
    if report["lock"] != sha256((path / "lock.json").read_bytes()).hexdigest():
        raise ValueError("Broken study lock")
    if sum(r["role"] == "reference" for r in roster) != 4 or any(
        r["product"] != path.name or (r["truth"] != "good" and r["role"] != "test")
        for r in roster
    ):
        raise ValueError("Unexpected cohort")
    actual = operating_points(cfg, report["records"])
    if not consistent(actual, report["operating"]):
        raise ValueError("Bad operating point")
    elapsed = [r["ms"] for r in report["records"]]
    if (
        not all(t > 0 for t in elapsed)
        or not consistent(report["p95_ms"], np.percentile(elapsed, 95))
        or not consistent(report["images_per_sec"], 1000 / np.mean(elapsed))
    ):
        raise ValueError("Bad time summary")
    stress = reader(path / "stress.json")
    normal = {c["image"]: c["scores"] for c in cfg["calibration"][:10]}
    if Counter((r["image"], r["change"]) for r in stress) != Counter(
        (k, p) for k in normal for p in PERTURB
    ):
        raise ValueError("Incomplete perturbations")
    flips = {}
    for method, t in cfg["thresholds"].items():
        flips[method] = [
            sum(
                (r["scores"][method] > t) != (normal[r["image"]][method] > t)
                for r in stress
                if r["change"] == kind
            )
            for kind in PERTURB
        ]
    return report, flips, cfg


def table():
    rows = [
        "# Operating points and localization",
        "",
        "[Design and limitations](README.md) · [Run the pipeline](../../docs/world.md)",
        "",
        "All rows are advisory. Rates below are percentages. AUPRO uses "
        "8-connected ground-truth regions and integrates to 30% background "
        "false positives at the 128 × 128 evaluation grid. This is the "
        "repository's implementation, not a claim of exact parity with "
        "another benchmark package. See linked JSON for per-family counts and "
        "one-sided 95% bounds.",
        "",
    ]
    times = [
        "## Shared runtime and robustness",
        "",
        "Each path computes all of its maps per image. Perturbations count changes in the four-reference bank decision on the first ten normal calibration images. The last column counts both directions of change.",
        "",
        "| Path | Set | p95 ms | Images/s | Brighter | Blur | Rotation | Scale | Total / 40 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    matched = {}
    for run, products in RUNS.items():
        rows.extend(
            [
                "## "
                + ("DINOv2 and SigLIP 2" if run == "joint" else "Visual ablation"),
                "",
                "| Product | Method | Defects | Good flagged | Precision | Recall | F1 | Escape | False call | AUROC | AUPRO | mIoU | Peak hits |",
                "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for name in products:
            sub = run + "/" + name
            path = ROOT / sub
            rep, flips, cfg = verify(path, run)
            roster = [
                (x["image"], x["sha256"], x["group"], x["role"]) for x in cfg["roster"]
            ]
            if name in matched and matched[name] != roster:
                raise ValueError("Different sample identities")
            matched[name] = roster
            for method, r in rep["operating"].items():
                values = [
                    r[k] for k in ("precision", "recall", "f1", "escape", "false_call")
                ]
                rates = " | ".join(
                    f"{v * 100:.1f}" if v is not None else "—" for v in values
                )
                rows.append(
                    f"| [{name}]({sub}/evaluation.json) | [{method}]({sub}/lock.json) | {r['tp']}/{r['defects']} | {r['fp']}/{r['good']} | {rates} | {r['auroc']:.3f} | {rep['aupro30'][method]:.3f} | {r['miou']:.3f} | {r['mask_hits']}/{r['masks']} |"
                )
            f = flips["bank"]
            times.append(
                f"| {run} | [{name}]({sub}/stress.json) | {rep['p95_ms']:.1f} | {rep['images_per_sec']:.1f} | {f[0]} | {f[1]} | {f[2]} | {f[3]} | {sum(f)} |"
            )
        rows.append("")
    rows.extend(times)
    rows.extend(
        [
            "",
            "## Selective SAM 3 refinement",
            "",
            "IoU includes missed annotated defects. The added median time is per flagged image. Original calls stay fixed.",
            "",
            "| Set | Reviewed | Changed masks | Baseline mIoU | Refined mIoU | Median ms |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for name in ("pcb1", "tiles"):
        folder = ROOT / "joint" / name
        sam = reader(folder / "refine.json")
        report = reader(folder / "evaluation.json")
        cases = sam["records"]
        flagged = [r for r in report["records"] if r["methods"]["bank"]["flagged"]]
        if (
            sam["study"] != report["lock"]
            or sam["method"] != "bank"
            or [r["image"] for r in flagged] != [r["image"] for r in cases]
        ):
            raise ValueError("Unpaired refinement")
        for r, s in zip(flagged, cases):
            orig = r["methods"]["bank"]
            if "union" in orig and not consistent(
                s["before"], orig["intersection"] / orig["union"]
            ):
                raise ValueError("Refinement changed baseline")
        base = report["operating"]["bank"]
        new = sum(r.get("after", 0.0) for r in cases) / base["masks"]
        rows.append(
            f"| [{name}](joint/{name}/refine.json) | {len(cases)} | {sum(r['changed'] for r in cases)} | {base['miou']:.4f} | {new:.4f} | {statistics.median(r['ms'] for r in cases):.1f} |"
        )
    return "\n".join(rows) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args()
    data = table()
    file = ROOT / "scores.md"
    if args.write:
        file.write_text(data, encoding="utf8")
    elif file.read_text(encoding="utf8") != data:
        raise ValueError("Stale foundation score table")
    print("Verified eight joint studies, ten visual studies and two SAM 3 comparisons")
