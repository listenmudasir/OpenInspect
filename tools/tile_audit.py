"""Check the locked tile decisions against independent family labels and source masks."""

import argparse
import csv
from pathlib import Path
import json
from collections import defaultdict

import cv2


def audit(base, study, overlays=None):
    index = {}
    for path in base.glob("MT_*/Imgs/exp3_*.jpg"):
        if path.stem in index:
            raise ValueError(f"Ambiguous source: {path.stem}")
        index[path.stem] = path
    result = json.loads((study / "results.json").read_text())
    height, width = result["shape"]
    if result.get("registration"):
        raise ValueError("Source masks require an unregistered tile study")
    if overlays is not None:
        overlays.mkdir(parents=True, exist_ok=False)
    counts = defaultdict(lambda: dict(images=0, flagged=0, peaks_in_mask=0))
    with (study / "test.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    if (
        len(set(r["image"] for r in rows)) != result["sizes"]["test"]
        or len(rows) != result["sizes"]["test"]
    ):
        raise ValueError("Incomplete or duplicate test evidence")
    for row in rows:
        path = index[Path(row["image"]).stem]
        family = path.parent.parent.name.removeprefix("MT_")
        if (family == "Free") != (row["truth"] == "good"):
            raise ValueError(f"Source label mismatch: {path.name}")
        mask = cv2.imread(str(path.with_suffix(".png")), cv2.IMREAD_GRAYSCALE)
        original = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if mask is None or original is None or mask.shape != original.shape:
            raise ValueError(f"Missing or misaligned source mask: {path.name}")
        mask = cv2.resize(mask, (width, height), interpolation=cv2.INTER_NEAREST) > 127
        x, y = int(row["x"]), int(row["y"])
        if not (0 <= x < width and 0 <= y < height):
            raise ValueError("Peak outside capture")
        flagged = row["decision"] == "REVIEW"
        if overlays is not None:
            # Render locally from the original public dataset. Keep images out of git.
            frame = cv2.resize(original, (width, height), interpolation=cv2.INTER_AREA)
            frame = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
            contours, _ = cv2.findContours(
                mask.astype("uint8"), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
            )
            cv2.drawContours(frame, contours, -1, (100, 240, 40), 1)
            cv2.drawMarker(frame, (x, y), (20, 100, 255), cv2.MARKER_CROSS, 15, 2)
            name = f"{family}-{row['decision']}-{path.stem}.png"
            if row["decision"] not in ("CLEAR", "REVIEW") or not cv2.imwrite(
                str(overlays / name), frame
            ):
                raise ValueError("Could not write tile evidence")
        entry = counts[family]
        entry["images"] += 1
        entry["flagged"] += int(flagged)
        entry["peaks_in_mask"] += int(flagged and mask[y, x])
    return dict(sorted(counts.items()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("study", type=Path)
    parser.add_argument(
        "--overlays", type=Path, help="New local directory for mask and peak overlays"
    )
    args = parser.parse_args()
    print(json.dumps(audit(args.source, args.study, args.overlays), indent=2))
