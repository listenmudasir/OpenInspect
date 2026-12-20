"""Render a deterministic top-side geometry test with independent fault labels."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

parts = [
    ("R1", "10k", "R", 160, 144, 0, ""),
    ("R2", "10k", "R", 400, 144, 90, ""),
    ("R3", "10k", "R", 640, 144, 0, ""),
    ("D1", "LED", "D", 160, 304, 0, ""),
    ("D2", "LED", "D", 400, 304, 90, ""),
    ("D3", "LED", "D", 640, 304, 180, ""),
    ("U1", "Logic", "IC", 160, 464, 0, "A1"),
    ("U2", "Timer", "IC", 400, 464, 0, "B2"),
    ("U3", "Logic", "IC", 640, 464, 90, "A1"),
]
marks = [[2, 36, 32, 32], [48, 36, 768, 32], [2, 2, 32, 576], [48, 2, 768, 576]]


def substrate():
    a = np.full((608, 800), 75, np.uint8)
    for _, _, x, y in marks:
        for r, color in ((10, 35), (8, 220), (5, 25), (3, 244)):
            cv2.circle(a, (x, y), r, color, -1)
    for ref, _, pkg, x, y, angle, _ in parts:
        cv2.putText(a, ref, (x - 17, y - 63), 0, 0.54, 198, 1, cv2.LINE_AA)
        for sign in (-1, 1):
            for t in [-24, -8, 8, 24] if pkg == "IC" else [0]:
                u, v = sign * (52 if pkg == "IC" else 32), t
                if angle == 90:
                    u, v = v, -u
                cv2.rectangle(
                    a, (x + u - 9, y + v - 7), (x + u + 9, y + v + 7), 185, -1
                )
    return a


def render(empty, target="", fault=""):
    a = empty.copy()
    for ref, _, pkg, x, y, angle, code in parts:
        if ref == target:
            if fault == "missing":
                continue
            if fault == "displaced":
                x += 7
            if fault == "polarity":
                angle += 180
            if fault == "rotation":
                angle += 90
            if fault == "marking":
                code = "B2" if code == "A1" else "A1"
        chip = np.zeros((129, 129), np.uint8)
        if pkg == "IC":
            for t in (40, 56, 72, 88):
                cv2.rectangle(chip, (10, t - 4), (118, t + 4), 226, -1)
            cv2.rectangle(chip, (20, 32), (108, 96), 29, -1)
            cv2.circle(chip, (29, 41), 6, 244, -1)
            cv2.putText(chip, code, (43, 73), 0, 0.7, 220, 2, cv2.LINE_AA)
        else:
            cv2.rectangle(chip, (30, 50), (98, 78), 222, -1)
            cv2.rectangle(chip, (39, 50), (89, 78), 24, -1)
            if pkg == "D":
                cv2.rectangle(chip, (44, 50), (52, 78), 194, -1)
        chip = np.rot90(chip, angle // 90)
        window = a[y - 64 : y + 65, x - 64 : x + 65]
        np.copyto(window, chip, where=chip > 0)
    return a


def generate(root, repeats=1):
    if repeats < 1:
        raise ValueError("At least one repeat")
    root.mkdir(parents=True, exist_ok=False)
    captures = root / "captures"
    captures.mkdir()
    bom = "Ref,Value,Package,Marking\n"
    placement = "Ref,Val,Package,PosX,PosY,Rot,Side\n"
    for ref, val, pkg, x, y, angle, code in parts:
        bom += f"{ref},{val},{pkg},{code}\n"
        placement += f"{ref},{val},{pkg},{x / 16},{(608 - y) / 16},{angle},top\n"
    (root / "bom.csv").write_text(bom)
    (root / "placements.csv").write_text(placement)
    packages = {
        p: dict(
            body_mm=[6, 4.5] if p == "IC" else [4.5, 2],
            polarized=p != "R",
            search_mm=0.875,
            tolerance_mm=0.25,
            min_match=0.72,
        )
        for p in ("R", "D", "IC")
    }
    packages["IC"]["mark_mm"] = [3, 1.75]
    plan = dict(revision="SYNTH-01", fiducials=marks, packages=packages)
    (root / "board.json").write_text(json.dumps(plan, indent=2) + "\n")
    empty = substrate()
    cv2.imwrite(str(root / "empty.png"), empty)
    cv2.imwrite(str(root / "golden.png"), render(empty))
    rng = np.random.default_rng(731)
    truth = "board,ref,family\n"
    cases = [("", "good")] * 6
    for ref, _, pkg, *_ in parts:
        for family in ["missing", "displaced", "rotation"] + {
            "R": [],
            "D": ["polarity"],
            "IC": ["marking", "polarity"],
        }[pkg]:
            cases.append((ref, family))
    for i, (ref, family) in enumerate(cases * repeats):
        a = render(empty, ref, family)
        transform = cv2.getRotationMatrix2D((400, 304), rng.uniform(-0.25, 0.25), 1)
        transform[:, 2] += rng.integers(-4, 5, size=2)
        a = cv2.warpAffine(a, transform, (800, 608), borderMode=cv2.BORDER_REPLICATE)
        a = np.clip(
            a.astype(float) + rng.uniform(-5, 5) + rng.normal(0, 2, a.shape), 0, 255
        ).astype(np.uint8)
        name = f"board-{i:05}.png"
        if not cv2.imwrite(str(captures / name), a):
            raise OSError("Capture write failed")
        truth += f"{name},{ref},{family}\n"
    (root / "truth.csv").write_text(truth)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    generate(args.root, args.repeats)
