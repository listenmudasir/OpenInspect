"""Prepare mask paths for the localizer without changing the image split."""

import argparse
import csv
from pathlib import Path
import cv2
import numpy as np


def prepare(dataset, source, out):
    out.mkdir(parents=True, exist_ok=False)
    families = []
    visa = (dataset / "source_manifest.csv").exists()
    if visa:
        with (dataset / "source_manifest.csv").open() as stream:
            manifest = {r["prepared_image"]: r for r in csv.DictReader(stream)}
    else:
        paths = {}
        for p in source.glob("MT_*/Imgs/exp3_*.png"):
            if p.stem in paths:
                raise ValueError(f"Ambiguous tile source: {p.stem}")
            paths[p.stem] = p
    for split in ("validation", "test"):
        for image in sorted((dataset / split / "defect").iterdir()):
            key = image.relative_to(dataset).as_posix()
            if visa:
                row = manifest[key]
                maskfile = (source / row["source_mask"]).resolve()
                if not maskfile.is_relative_to(source.resolve()):
                    raise ValueError("Source path outside dataset")
                original = source / row["source_image"]
                family = Path(row["source_image"]).parts[0]
            else:
                maskfile = paths[image.stem]
                original = maskfile.with_suffix(".jpg")
                family = maskfile.parent.parent.name.removeprefix("MT_")
            mask = cv2.imread(str(maskfile), 0)
            raw = cv2.imread(str(original), 0)
            current = cv2.imread(str(image), 0)
            if (
                mask is None
                or raw is None
                or current is None
                or raw.shape != mask.shape
            ):
                raise ValueError(f"Missing or misaligned input: {key}")
            if not visa:
                raw = cv2.resize(raw, current.shape[::-1], interpolation=cv2.INTER_AREA)
                mask = cv2.resize(
                    mask, current.shape[::-1], interpolation=cv2.INTER_NEAREST
                )
            if not np.array_equal(raw, current) or (
                split == "validation" and not np.any(mask)
            ):
                raise ValueError(f"Wrong source or empty mask: {key}")
            target = (out / key).with_suffix(".png")
            target.parent.mkdir(parents=True, exist_ok=True)
            if not cv2.imwrite(str(target), np.uint8(mask > 0) * 255):
                raise OSError(target)
            families.append((key, family))
    with (out / "families.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["image", "family"])
        writer.writerows(families)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("dataset", "source", "out"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    prepare(args.dataset, args.source, args.out)
