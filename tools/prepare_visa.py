"""Prepare one official VisA 1-class object split for OpenInspect evaluation."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil

import cv2
import numpy as np


def read_image(path: Path) -> np.ndarray:
    encoded = np.fromfile(path, dtype=np.uint8)
    image = cv2.imdecode(encoded, cv2.IMREAD_UNCHANGED) if encoded.size else None
    if image is None or image.dtype != np.uint8:
        raise ValueError(f"Expected a readable 8-bit image: {path}")
    if image.ndim == 3:
        image = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return image


def digest(path: Path) -> str:
    hasher = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(block)
    return hasher.hexdigest()


def contained(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if Path(relative).is_absolute() or not path.is_relative_to(root):
        raise ValueError(f"Dataset path escapes root: {relative}")
    if not path.is_file():
        raise ValueError(f"Missing VisA file: {relative}")
    return path


def prepare(root: Path, split_file: Path, category: str, out: Path) -> dict:
    root = root.resolve(strict=True)
    split_file = split_file.resolve(strict=True)
    if out.exists():
        raise ValueError(f"Output already exists: {out}")
    out_resolved = out.resolve()
    if out_resolved.is_relative_to(root):
        raise ValueError("Output must be outside the source dataset")

    with split_file.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    required = {"object", "split", "label", "image", "mask"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError("Expected the official VisA 1cls.csv columns")
    selected = [row for row in rows if row["object"].lower() == category.lower()]
    train = [row for row in selected if row["split"] == "train"]
    official_test = [row for row in selected if row["split"] == "test"]
    if not train or not official_test:
        raise ValueError(f"No official train/test rows for {category}")
    if any(row["label"] != "normal" for row in train):
        raise ValueError("Official 1-class training split must contain normal images only")
    if any(row["label"] not in ("normal", "anomaly") for row in official_test):
        raise ValueError("Unexpected VisA test label")

    test_by_label = {
        label: sorted(
            (row for row in official_test if row["label"] == label),
            key=lambda row: sha256(row["image"].encode()).hexdigest(),
        )
        for label in ("normal", "anomaly")
    }
    if any(len(group) < 6 for group in test_by_label.values()):
        raise ValueError("Need at least six test examples per label to split safely")

    assignments = [(row, "fit", "good") for row in train]
    for label, group in test_by_label.items():
        midpoint = len(group) // 2
        mapped = "good" if label == "normal" else "defect"
        assignments.extend((row, "validation", mapped) for row in group[:midpoint])
        assignments.extend((row, "test", mapped) for row in group[midpoint:])

    seen = set()
    shapes = set()
    output_rows = []
    provenance = []
    for row, split, label in assignments:
        source = contained(root, row["image"])
        if row["image"] in seen:
            raise ValueError(f"Duplicate split entry: {row['image']}")
        seen.add(row["image"])
        image = read_image(source)
        shapes.add(image.shape)
        if label == "defect":
            contained(root, row["mask"])
        if split == "fit" and label == "defect":
            raise ValueError("Defective images cannot enter fit")
        filename = sha256(row["image"].encode()).hexdigest()[:12] + source.suffix.lower()
        key = f"{split}/{label}/{filename}"
        destination = out / key
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
        output_rows.append((key, row["image"]))
        provenance.append(
            {
                "prepared_image": key,
                "source_image": row["image"],
                "source_mask": row["mask"],
                "official_split": row["split"],
                "official_label": row["label"],
                "openinspect_split": split,
                "openinspect_label": label,
                "sha256": digest(source),
            }
        )

    if len(shapes) != 1:
        raise ValueError(f"Category has inconsistent grayscale image shapes: {sorted(shapes)}")
    for split in ("validation", "test"):
        for label in ("good", "defect"):
            count = sum(
                item["openinspect_split"] == split
                and item["openinspect_label"] == label
                for item in provenance
            )
            if count < 3:
                raise ValueError(f"Need at least three {label} images in {split}")

    with (out / "groups.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["image", "group"])
        writer.writerows(sorted(output_rows))
    with (out / "source_manifest.csv").open(
        "w", newline="", encoding="utf-8"
    ) as stream:
        fields = list(provenance[0])
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(provenance, key=lambda row: row["prepared_image"]))

    counts = {
        split: {
            label: sum(
                item["openinspect_split"] == split
                and item["openinspect_label"] == label
                for item in provenance
            )
            for label in ("good", "defect")
        }
        for split in ("fit", "validation", "test")
    }
    metadata = {
        "dataset": "VisA",
        "category": category.lower(),
        "license": "CC BY 4.0; attribution required",
        "source": "https://github.com/amazon-science/spot-diff",
        "split_file_sha256": digest(split_file),
        "shape": list(next(iter(shapes))),
        "counts": counts,
        "validation_test_policy": (
            "Official test rows were deterministically split 50/50 by label "
            "using SHA-256 of source image path; the second half is locked test."
        ),
        "grouping_limitation": (
            "The public split identifies images, not physical PCB instances; "
            "repeated physical items cannot be excluded from crossing partitions."
        ),
    }
    (out / "dataset.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    return metadata


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="Extracted VisA root directory")
    parser.add_argument("split_file", type=Path, help="Official split_csv/1cls.csv")
    parser.add_argument("category", choices=("pcb1", "pcb2", "pcb3", "pcb4", "capsules"))
    parser.add_argument("out", type=Path, help="New output dataset directory")
    args = parser.parse_args()
    try:
        metadata = prepare(args.dataset, args.split_file, args.category, args.out)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Cannot prepare VisA split: {error}\n")
    print(json.dumps(metadata, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
