"""Build reproducible image-level examples from upstream datasets."""

import argparse
import csv
from hashlib import sha256
from pathlib import Path

import cv2
import numpy as np


class Writer:
    def __init__(self, root):
        self.root = root
        self.rows = []
        self.seen = set()

    def emit(self, split, label, group, name, image, ref=None):
        if split == "fit" and label == "defect":
            return False
        if min(np.ptp(image), np.ptp(ref) if ref is not None else 255) < 3:
            return False
        digest = sha256(image.tobytes()).hexdigest()
        if digest in self.seen:
            return False
        self.seen.add(digest)
        key = f"{split}/{label}/{name}.png"
        for folder, frame in [(self.root, image), (self.root / "references", ref)]:
            if frame is not None:
                (folder / key).parent.mkdir(parents=True, exist_ok=True)
                if not cv2.imwrite(str(folder / key), frame):
                    raise OSError(key)
        self.rows.append([key, group])
        return True

    def finish(self):
        with (self.root / "groups.csv").open("w", newline="") as f:
            out = csv.writer(f, lineterminator="\n")
            out.writerow(["image", "group"])
            out.writerows(self.rows)
        from collections import Counter

        print(dict(Counter("/".join(p.split("/")[:2]) for p, _ in self.rows)))


def pcb(base, writer, small, pilot):
    # Both parent capture IDs and upstream directory groups stay in one split.
    assignments = {
        "fit": ("13000", "77000"),
        "validation": ("44000", "50600"),
        "test": ("12100", "12300", "90100"),
    }
    if not pilot:
        assignments["validation"] += assignments["test"]
        assignments["test"] = ("00041",)
    for split, ids in assignments.items():
        for group in ids:
            upstream = (
                "test.txt" if group in ("12100", "12300", "90100") else "trainval.txt"
            )
            pairs = (base / upstream).read_text().splitlines()
            lines = [line for line in pairs if line.startswith("group" + group + "/")]
            lines.sort(key=lambda line: sha256(line.encode()).hexdigest())
            for line in lines[: (12 if small else 200 if group == "00041" else 48)]:
                rel, txt = line.split()
                part = (base / rel).stem
                im, ref = [
                    cv2.imread(
                        str((base / rel).with_name(part + "_" + tag + ".jpg")), 0
                    )
                    for tag in ("test", "temp")
                ]
                boxes = np.loadtxt(base / txt, dtype=int, ndmin=2)[:, :4]
                # Use all unambiguous quadrants. Exclude clipped annotations.
                for y in (0, 320):
                    for x in (0, 320):
                        a, b, c, d = boxes.T
                        touches = (a < x + 320) & (b < y + 320) & (c >= x) & (d >= y)
                        inside = (a >= x) & (b >= y) & (c < x + 320) & (d < y + 320)
                        if (touches & ~inside).any():
                            continue
                        label = "defect" if inside.any() else "good"
                        writer.emit(
                            split,
                            label,
                            part,
                            f"{part}_{x}_{y}",
                            im[y : y + 320, x : x + 320],
                            ref[y : y + 320, x : x + 320],
                        )


def tiles(base, writer):
    for folder in sorted(base.glob("MT_*")):
        good = folder.name == "MT_Free"
        files = sorted(
            folder.glob("Imgs/exp3_*.jpg"),
            key=lambda f: sha256(f.read_bytes()).digest(),
        )
        for i, f in enumerate(files):
            if good:
                split = "fit" if i < 70 else "validation" if i < 110 else "test"
            else:
                split = "validation" if i < len(files) // 2 else "test"
            a = cv2.resize(
                cv2.imread(str(f), 0), (320, 240), interpolation=cv2.INTER_AREA
            )
            writer.emit(split, "good" if good else "defect", f.stem, f.stem, a)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", choices=["pcb", "tiles"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument(
        "--pilot", action="store_true", help="Earlier development split for PCB"
    )
    parser.add_argument(
        "--small", action="store_true", help="First 12 sources per PCB group"
    )
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    writer = Writer(args.out)
    if args.source == "pcb":
        pcb(args.directory, writer, args.small, args.pilot)
    else:
        tiles(args.directory, writer)
    writer.finish()
