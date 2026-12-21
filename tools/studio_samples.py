"""Copy the attributed VisA teaching set unchanged and verify image provenance."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/studio/samples"
MANIFEST = (
    ROOT / "benchmarks/open-data-2026-12-20/overhaul/visa/pcb1/source_manifest.csv"
)
SELECTION = {
    "reference": ["0687"],
    "defect": ["013", "012", "073", "002", "075"],
    "good": ["0735", "0621", "0674"],
}


def build(source=None):
    with MANIFEST.open() as stream:
        records = {
            Path(row["source_image"]).stem: row for row in csv.DictReader(stream)
        }
    files = []
    for role, codes in SELECTION.items():
        for code in codes:
            item = records[code]
            expected = ("fit", "good") if role == "reference" else ("validation", role)
            if (item["openinspect_split"], item["openinspect_label"]) != expected:
                raise ValueError(f"Unexpected split for {code}")
            entry = {"role": role, "sources": {}}
            for kind in ["image", "mask"]:
                original = item[f"source_{kind}"]
                if not original:
                    continue
                path = OUT / Path(original).name
                if source:
                    shutil.copyfile(source / original, path)
                digest = sha256(path.read_bytes()).hexdigest()
                if kind == "image" and digest != item["sha256"]:
                    raise ValueError(f"Unexpected image bytes for {code}")
                entry[kind] = path.name
                entry["sources"][original] = digest
            files.append(entry)
    data = json.dumps(files, indent=2) + "\n"
    manifest = OUT / "manifest.json"
    if source:
        manifest.write_text(data)
    elif manifest.read_text() != data:
        raise ValueError("VisA example files and manifest disagree")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--copy-from", type=Path, help="VisA root containing pcb1/")
    build(cli.parse_args().copy_from)
