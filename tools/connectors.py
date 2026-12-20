"""Generate an original, labeled connector fixture for exercising the full workflow."""

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np


def fixture(rng, defect):
    # A planar fixture with eight exposed contacts and two alignment holes.
    h, w = 308, 512
    frame = np.full((h, w), 35, np.uint8)
    cv2.rectangle(frame, (16, 20), (495, 287), 71, -1)
    cv2.rectangle(frame, (18, 22), (493, 285), 55, 2)
    for x in (43, 469):
        for y in (50, 258):
            for r, c in ((18, 34), (15, 154), (11, 28), (7, 11)):
                cv2.circle(frame, (x, y), r, c, -1, cv2.LINE_AA)
    for i in range(8):
        x = 95 + 46 * i
        cv2.line(frame, (x, 30), (x, 274), 125, 7)
        for y in (44, 264):
            cv2.rectangle(frame, (x - 11, y - 7), (x + 11, y + 7), 168, -1)
    for offset, c in [(0, 23), (5, 133), (9, 65), (17, 21)]:
        cv2.rectangle(
            frame, (51 + offset, 64 + offset), (461 - offset, 244 - offset), c, -1
        )
    idx = int(rng.integers(1, 7))
    for i in range(8):
        x = 95 + 46 * i + int(rng.integers(-1, 2))
        cv2.rectangle(frame, (x - 16, 89), (x + 16, 219), 43, -1)
        if i == idx and defect == "missing":
            continue
        cv2.rectangle(
            frame, (x - 10, 95), (x + 10, 213), int(rng.integers(156, 182)), -1
        )
        cv2.rectangle(frame, (x - 6, 98), (x + 5, 209), 206, -1)
        cv2.rectangle(frame, (x - 8, 114), (x + 8, 124), 234, -1)
        cv2.line(frame, (x - 7, 193), (x + 7, 193), 150, 2)
    if defect == "bridge":
        y = int(rng.integers(130, 182))
        cv2.rectangle(frame, (95 + 46 * idx, y), (95 + 46 * (idx + 1), y + 10), 184, -1)
    if defect == "pit":
        cv2.circle(
            frame,
            (95 + 46 * idx, int(rng.integers(135, 187))),
            int(rng.integers(4, 8)),
            26,
            -1,
        )
    m = cv2.getRotationMatrix2D((256, 154), rng.uniform(-0.22, 0.22), 1)
    m[:, 2] += rng.uniform(-1.6, 1.6, 2)
    image = cv2.warpAffine(frame, m, (w, h), borderMode=cv2.BORDER_REPLICATE)
    image = cv2.GaussianBlur(image, (5, 5), rng.uniform(0.55, 1.05))
    ramp = np.linspace(-1, 1, w) * rng.uniform(-9, 9)
    return np.clip(
        image.astype(float) * rng.uniform(0.93, 1.07)
        + ramp
        + rng.normal(0, 3, image.shape)
        + rng.uniform(-5, 5),
        0,
        255,
    ).astype("uint8")


def generate(out, *, packaging=False):
    out.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(1207)
    with (out / "groups.csv").open("w", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["image", "group"])
        for split, n in [("fit", 24), ("validation", 36), ("test", 48)]:
            if packaging and split == "test":
                # Separate packaging cohort. Never replace the small HOLD regression.
                rng = np.random.default_rng(20261220)
                n = 120
            for i in range(n if split == "fit" else n * 2):
                kind = "good" if i < n else ["missing", "bridge", "pit"][i % 3]
                label = "good" if kind == "good" else "defect"
                path = out / split / label / f"J8-{split[0]}{i + 1:03}.png"
                path.parent.mkdir(exist_ok=True, parents=True)
                if not cv2.imwrite(str(path), fixture(rng, kind)):
                    raise OSError(path)
                writer.writerow([path.relative_to(out).as_posix(), path.stem])


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("out", type=Path)
    cli.add_argument(
        "--packaging",
        action="store_true",
        help="Use a separate 120 good + 120 defective synthetic test cohort",
    )
    args = cli.parse_args()
    generate(args.out, packaging=args.packaging)
