"""Resolve labeled folders, respecting physical group and content boundaries."""

import csv
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from .runtime import FORMATS, read


@dataclass(frozen=True)
class Sample:
    path: Path
    reference: Path | None
    label: str
    key: str
    group: str

    def load(self):
        return read(self.path), read(self.reference) if self.reference else None


def fingerprint(image):
    return sha256(str(image.shape).encode() + image.tobytes()).hexdigest()


def dataset(root, allow_shift=False):
    paired = (root / "references").is_dir()
    groups = {}
    if (root / "groups.csv").is_file():
        with (root / "groups.csv").open(newline="", encoding="utf-8-sig") as fp:
            for row in csv.DictReader(fp):
                key, group = row["image"], row["group"].strip()
                if key in groups or not group:
                    raise ValueError(f"Duplicate key or missing group: {key}")
                groups[key] = group
    parts, seen, splits, shape, digests = {}, {}, {}, None, {}
    for split in ("fit", "validation", "test"):
        items = []
        for label in ("good", "defect"):
            folder = root / split / label
            if not folder.is_dir() and split == "fit" and label == "defect":
                continue
            paths = sorted(
                p
                for p in folder.glob("*")
                if p.is_file() and p.suffix.lower() in FORMATS
            )
            if split == "fit" and label == "defect":
                if paths:
                    raise ValueError("Fit uses good examples only")
                continue
            if not paths:
                raise ValueError(f"No images in {folder}")
            for path in paths:
                key = path.relative_to(root).as_posix()
                group = groups[key] if groups else key
                if parts.setdefault(group, split) != split:
                    raise ValueError(f"Group crosses splits: {group}")
                ref = root / "references" / key if paired else None
                item = Sample(path, ref, label, key, group)
                image, template = item.load()
                if shape is None:
                    shape = image.shape
                if (not allow_shift and image.shape != shape) or (
                    paired and template.shape != shape
                ):
                    raise ValueError(f"Inconsistent dimensions at {key}")
                digest = fingerprint(image)
                if digest in seen:
                    raise ValueError(f"Duplicate capture: {seen[digest]} and {key}")
                seen[digest] = key
                digests[key] = [
                    digest,
                    fingerprint(template) if paired else None,
                    group,
                ]
                items.append(item)
        splits[split] = items
    if paired and set(seen).intersection(row[1] for row in digests.values()):
        raise ValueError("A paired reference duplicates a capture. Check routing.")
    if (root / "groups.csv").exists() and groups.keys() != digests.keys():
        raise ValueError("groups.csv must cover exactly the input images")
    return splits, dict(shape=list(shape), paired=paired, grouped=bool(groups)), digests
