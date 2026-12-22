"""Product manifests for reference-guided, paired and unpaired inspection."""

import csv
from hashlib import sha256
import json
from pathlib import Path

import cv2
import numpy as np

from .teach import decode, fingerprint


def digest(raw):
    return sha256(raw).hexdigest()


def folders(root, product, count, masks=None):
    """Adapt the existing grouped OpenInspect layout without using validation defects."""
    groups = {}
    if (root / "groups.csv").exists():
        with (root / "groups.csv").open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                if not r["group"].strip() or r["image"] in groups:
                    raise ValueError("Invalid group manifest")
                groups[r["image"]] = r["group"]
    families = {}
    if masks and (masks / "families.csv").exists():
        with (masks / "families.csv").open(encoding="utf-8-sig", newline="") as f:
            families = {r["image"]: r["family"] for r in csv.DictReader(f)}
    rows = []
    for directory, role in [
        ("fit/good", "reference"),
        ("validation/good", "calibration"),
        ("test/good", "test"),
        ("test/defect", "test"),
    ]:
        if role == "reference" and count == 0:
            continue
        paths = sorted(p for p in (root / directory).iterdir() if p.is_file())
        if role == "reference":
            if len(paths) < count:
                raise ValueError("Too few normal references")
            paths = paths[:count]
        for path in paths:
            key = path.relative_to(root).as_posix()
            r = dict(
                product=product,
                role=role,
                image=key,
                group=groups[key] if groups else key,
                truth=path.parent.name,
            )
            if masks and r["truth"] == "defect":
                r.update(
                    mask=Path(key).with_suffix(".png").as_posix(),
                    family=families.get(key, "unspecified"),
                )
            rows.append(r)
    return rows


def read_manifest(path):
    return [
        json.loads(r) for r in path.read_text(encoding="utf8").splitlines() if r.strip()
    ]


def resolve(root, key):
    if not isinstance(key, str) or not key or Path(key).is_absolute():
        raise ValueError("Expected relative path")
    path = (root / key).resolve(strict=True)
    if not path.is_file() or not path.is_relative_to(root.resolve()):
        raise ValueError("Path outside data root")
    return path


def mask_data(row, masks):
    raw = resolve(masks, row["mask"]).read_bytes()
    if "mask_sha256" in row and row["mask_sha256"] != digest(raw):
        raise ValueError("Annotation changed")
    mask = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
    if mask is None or mask.dtype != np.uint8 or list(mask.shape) != row["shape"]:
        raise ValueError("Expected aligned single-channel 8-bit mask")
    return mask > 0, digest(raw)


def capture(root, row):
    raw = resolve(root, row["image"]).read_bytes()
    if digest(raw) != row["sha256"]:
        raise ValueError("Capture changed")
    return decode(raw)


def validate(root, rows, masks=None):
    if not rows or len({r["product"] for r in rows}) != 1:
        raise ValueError("One product per study")
    groups = {}
    files = set()
    seen = set()
    roster = []
    for item in rows:
        r = dict(item)
        role = r["role"]
        if (
            role not in ("reference", "calibration", "test")
            or not r["product"].strip()
            or not r["group"].strip()
        ):
            raise ValueError("Invalid role, product or group")
        if r["truth"] not in ("defect", "good") or (
            role != "test" and r["truth"] != "good"
        ):
            raise ValueError("Use good references and good calibration only")
        if r["image"] in files or groups.setdefault(r["group"], role) != role:
            raise ValueError("Duplicate image or group crossing partitions")
        files.add(r["image"])
        raw = resolve(root, r["image"]).read_bytes()
        if "sha256" in r and r["sha256"] != digest(raw):
            raise ValueError("Bad input hash")
        im = decode(raw)
        signature = fingerprint(im)
        if signature in seen:
            raise ValueError("Repeated decoded capture")
        seen.add(signature)
        h, w = im.shape[:2]
        r.update(shape=[h, w], sha256=digest(raw))
        if r.get("mask") or r.get("boxes"):
            if r["truth"] != "defect":
                raise ValueError("Unexpected annotation on good image")
            if r.get("mask"):
                _, r["mask_sha256"] = mask_data(r, masks or root)
            for box in r.get("boxes", []):
                x, y, a, b = box
                if (
                    any(type(v) is not int for v in box)
                    or min(x, y) < 0
                    or min(a, b) <= 0
                    or x + a > w
                    or y + b > h
                ):
                    raise ValueError("Box outside capture")
        roster.append(r)
    refs = {r["image"] for r in roster if r["role"] == "reference"}
    if len(refs) > 8:
        raise ValueError("Limit reference bank to eight views")
    for r in roster:
        if "pair" in r and (r["role"] == "reference" or r["pair"] not in refs):
            raise ValueError("Unknown paired reference")
    if {r["truth"] for r in roster if r["role"] == "test"} != {"good", "defect"}:
        raise ValueError("Test requires both classes")
    if len({r.get("pair") is not None for r in roster if r["role"] != "reference"}) > 1:
        raise ValueError("Use the same pairing protocol for calibration and test")
    return roster
