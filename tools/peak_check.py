"""Evaluate one predicted peak per reviewed DeepPCB crop on the reserved group."""

import argparse
import csv
from pathlib import Path

import numpy as np


def peak_check(data, results):
    targets = hits = overlap = 0
    with (results / "test.csv").open(encoding="utf-8") as stream:
        for row in csv.DictReader(stream):
            if row["truth"] != "defect":
                continue
            targets += 1
            if row["decision"] != "REVIEW":
                continue
            hits += 1
            board, left, top = Path(row["image"]).stem.split("_")
            if not board.startswith("00041"):
                raise ValueError("This check expects the reserved DeepPCB group 00041")
            boxes = np.loadtxt(data / f"group00041/00041_not/{board}.txt", ndmin=2)
            x, y = int(left) + int(row["x"]), int(top) + int(row["y"])
            a, b, c, d = boxes[:, :4].T
            overlap += int(((a <= x) & (c >= x) & (b <= y) & (d >= y)).any())
    print(
        f"{overlap}/{hits} reviewed defect peaks inside an annotated box, {targets} defect crops total."
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pcb_data", type=Path)
    p.add_argument("results", type=Path)
    args = p.parse_args()
    peak_check(args.pcb_data, args.results)
