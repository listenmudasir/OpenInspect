"""Read a top-side assembly from a flat BOM and placement CSV or X3 component layer."""

import csv
import math
import re


def number(value, name):
    try:
        v = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Expected number for {name}") from exc
    if not math.isfinite(v):
        raise ValueError(f"Non-finite {name}")
    return v


def unique(target, key, value):
    if (
        not isinstance(key, str)
        or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]*", key)
        or key in target
    ):
        raise ValueError(f"Duplicate or invalid designator {key!r}")
    target[key] = value


def table(path, columns):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        if not set(columns.split()).issubset(fields) or len(set(fields)) != len(fields):
            raise ValueError(f"{path.name} requires {columns}")
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"Invalid row in {path.name}")
            yield {k: v.strip() for k, v in row.items()}


def gerber(path):
    try:
        from gerbonara.rs274x import GerberFile
        from gerbonara.graphic_objects import Flash
        from gerbonara.utils import MM
    except ImportError as exc:
        raise ValueError("Install openinspect-aoi[gerber] for X3 import") from exc
    try:
        layer = GerberFile.from_string(path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise ValueError(f"Cannot decode Gerber layer: {exc}") from exc
    if layer.file_attrs.get(".FileFunction") != ("Component", "L1", "Top"):
        raise ValueError("Expected a Gerber X3 Component,L1,Top layer")
    positions = {}
    for obj in layer.objects:
        if not isinstance(obj, Flash) or dict(obj.aperture.attrs or ()).get(
            ".AperFunction"
        ) != ("ComponentMain",):
            continue
        ref = obj.attrs.get(".C", ())
        rotation = obj.attrs.get(".CRot", ())
        if not obj.polarity_dark or len(ref) != 1 or len(rotation) != 1:
            raise ValueError(
                "Expected one designator and rotation per positive component flash"
            )
        unique(
            positions,
            ref[0],
            (
                number(MM(obj.x, obj.unit), "X"),
                number(MM(obj.y, obj.unit), "Y"),
                number(rotation[0], "angle"),
            ),
        )
    return positions


def design(folder):
    bom = {}
    for row in table(folder / "bom.csv", "Ref Value Package"):
        if not row["Value"] or not row["Package"]:
            raise ValueError("Empty part value or package")
        unique(bom, row["Ref"], row)
    if not bom:
        raise ValueError("Empty BOM")
    positions = {}
    if (folder / "placements.csv").exists():
        for row in table(folder / "placements.csv", "Ref PosX PosY Rot Side"):
            ref = row["Ref"]
            if row["Side"].lower() != "top":
                raise ValueError(f"{ref}: only top placement supported")
            unique(
                positions,
                ref,
                tuple(number(row[k], k) for k in ("PosX", "PosY", "Rot")),
            )
            for k, target in (("Val", "Value"), ("Package", "Package")):
                if k in row and row[k] != bom.get(ref, {}).get(target):
                    raise ValueError(f"{ref}: {k} mismatch")
        if positions.keys() != bom.keys():
            raise ValueError(
                "BOM/placement mismatch: " + str(sorted(bom.keys() ^ positions.keys()))
            )
    if (folder / "components.gbr").exists():
        flashes = gerber(folder / "components.gbr")
        if flashes.keys() != bom.keys():
            raise ValueError("BOM/Gerber designators mismatch")
        for ref, (x, y, angle) in positions.items():
            gx, gy, ga = flashes[ref]
            if (
                math.hypot(gx - x, gy - y) > 0.01
                or abs(math.remainder(ga - angle, 360)) > 0.1
            ):
                raise ValueError(f"{ref}: Gerber disagrees with placement")
        positions = positions or flashes
    if not positions:
        raise ValueError("Supply placements.csv or components.gbr")
    if len({(x, y) for x, y, _ in positions.values()}) != len(positions):
        raise ValueError("Overlapping component centers")
    return [(ref, bom[ref], positions[ref]) for ref in sorted(bom)]
