"""Recompute locked study outcomes from CSVs and publish the offline explorer data."""

import argparse
import csv
import json
import math
from pathlib import Path

from openinspect.search import failures, metrics, qualification_failures

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = "benchmarks/open-data-2026-12-20/overhaul"
STUDIES = [
    *[(f"VisA PCB{i}", f"{PUBLIC}/visa/pcb{i}", "Public") for i in range(1, 5)],
    ("Tiles · variation", f"{PUBLIC}/tiles", "Public"),
    ("Tiles · learned", "benchmarks/tiles-learned", "Historical"),
    ("Tiles · binary", "benchmarks/tiles", "Historical"),
    ("DeepPCB · 7bbe60b", "benchmarks/pcb", "Historical"),
    ("Registered connectors", "benchmarks/registered", "Synthetic"),
    ("Small connectors", "benchmarks/connectors-held", "Synthetic"),
    ("Packaging check", "docs", "Synthetic"),
]


def split(folder, name, result, recorded):
    method = result["method"]
    rows = []
    seen = set()
    with (folder / f"{name}.csv").open(encoding="utf8", newline="") as stream:
        for row in csv.DictReader(stream):
            if row["method"] != method:
                if name == "test":
                    raise ValueError("Unexpected test method")
                continue
            image = row["image"]
            if not image or image in seen or row["truth"] not in ("good", "defect"):
                raise ValueError(f"Duplicate image or invalid label in {name}: {image}")
            seen.add(image)
            for key in ("score", "ms", "read_and_score_ms", "threshold"):
                row[key] = float(row[key])
                if not math.isfinite(row[key]) or (key.endswith("ms") and row[key] < 0):
                    raise ValueError(f"Invalid {key} for {image}")
            decision = "REVIEW" if row["score"] > result["threshold"] else "CLEAR"
            if row["threshold"] != result["threshold"] or row["decision"] != decision:
                raise ValueError(f"Threshold or decision mismatch for {image}")
            rows.append(row)
    if {r["truth"] for r in rows} != {"good", "defect"}:
        raise ValueError(f"Missing class in {name}")
    actual = metrics(rows, result["threshold"])
    for key, val in actual.items():
        if key not in recorded and key in (
            "confidence",
            "recall_lower_95",
            "false_call_upper_95",
        ):
            continue
        if not math.isclose(recorded[key], val, rel_tol=1e-10, abs_tol=1e-12):
            raise ValueError(f"{name} {key} differs from results.json")
    return actual, rows


def audit(folder, title, source, kind):
    result = json.loads((folder / "results.json").read_text())
    limits = result["limits"]
    if not (
        0 < limits["min_recall"] <= 1
        and 0 <= limits["max_false"] < 1
        and math.isfinite(limits["max_ms"])
        and limits["max_ms"] > 0
    ):
        raise ValueError("Invalid operating limits")
    (winner,) = [t for t in result["trials"] if t["method"] == result["method"]]
    if winner["threshold"] != result["threshold"]:
        raise ValueError("Selected threshold differs from trial")
    val, _ = split(folder, "validation", result, winner["validation"])
    test, rows = split(folder, "test", result, result["test"])
    reasons = failures(val, limits)
    issues = qualification_failures(test, limits)
    status = "HOLD" if reasons or issues else "QUALIFIED"
    if reasons != winner["failed"]:
        raise ValueError("Validation failures differ from recorded trial")
    if "qualification" in result and result["status"] != status:
        raise ValueError("Recorded status disagrees with the current gate")
    # Round summary floats for byte stability across NumPy versions.
    return dict(
        title=title,
        source=source,
        kind=kind,
        method=winner["name"],
        threshold=result["threshold"],
        limits=limits,
        original=result["status"],
        status=status,
        validation=reasons,
        issues=issues,
        test={k: round(v, 10) for k, v in test.items()},
        rows=[
            [r["image"], r["truth"], r["score"], r["read_and_score_ms"]] for r in rows
        ],
    )


def snapshot(studies):
    # A private report can contain arbitrary filenames, including HTML delimiters.
    data = json.dumps(studies, allow_nan=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    return f"const studies={data};\n"


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    mode = cli.add_mutually_exclusive_group()
    mode.add_argument(
        "--write", action="store_true", help="Refresh published benchmark data"
    )
    mode.add_argument("--study", type=Path, help="Audit a local results directory")
    cli.add_argument(
        "--out", type=Path, help="New, self-contained HTML file for --study"
    )
    args = cli.parse_args()
    if bool(args.out) != bool(args.study):
        cli.error("Supply --study and --out together")
    if args.study:
        studies = [audit(args.study, args.study.name, "", "Local")]
    else:
        studies = [
            audit(ROOT / path, title, path, kind) for title, path, kind in STUDIES
        ]
    for item in studies:
        print(f"{item['title']:<24} {item['status']:<10} {len(item['rows'])} test rows")
    data = snapshot(studies)
    if args.study:
        template = (ROOT / "docs/explore.html").read_text(encoding="utf8")
        with args.out.open("x", encoding="utf8") as stream:
            stream.write(
                template.replace(
                    '<script src="assets/studies.js"></script>',
                    f"<script>{data}</script>",
                )
            )
    else:
        path = ROOT / "docs/assets/studies.js"
        if args.write:
            path.write_text(data, encoding="utf8")
        elif path.read_text(encoding="utf8") != data:
            cli.error(
                "Explorer is stale. Inspect the changed inputs before running --write."
            )


if __name__ == "__main__":
    try:
        main()
    except (KeyError, ValueError, OSError, TypeError, csv.Error) as exc:
        raise SystemExit(f"Cannot audit study: {exc}") from exc
