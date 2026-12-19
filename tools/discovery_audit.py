"""Evaluate grouping after scoring. Labels enter only after assignments are fixed."""

import argparse
import csv
import json
from math import comb
from collections import Counter, defaultdict
from pathlib import Path

import cv2
import numpy as np

from openinspect.discovery import descriptor, closest
from openinspect.runtime import load_encoder, read, response
from openinspect.learned import fit_bank
from openinspect.data import dataset
from hashlib import sha256


def evaluate(groups):
    support = Counter()
    cells = Counter()
    for group, names in groups.items():
        support.update(names)
        cells.update((group, name) for name in names)

    def pairs(counts):
        return sum(comb(n, 2) for n in counts)

    matches = pairs(cells.values())
    predicted = pairs(map(len, groups.values()))
    actual = pairs(support.values())
    return dict(
        images=sum(support.values()),
        same_group_pairs=predicted,
        same_family_pairs=actual,
        correct_pairs=matches,
        precision=matches / predicted if predicted else None,
        recall=matches / actual if actual else None,
        groups={k: dict(Counter(v)) for k, v in groups.items()},
    )


def tiles(root, encoder, source):
    base = Path("benchmarks/tiles-learned")
    config = json.loads((base / "locked.json").read_text())
    raw = encoder.read_bytes()
    if sha256(raw).hexdigest() != config["learned"]["encoder_sha256"]:
        raise ValueError("Use the encoder from the published study")
    model = dict(encoder=np.frombuffer(raw, dtype=np.uint8))
    load_encoder(model)
    splits, _, _ = dataset(root)
    model["deep_bank"] = fit_bank(splits["fit"], config, model)
    # No runner or transferable model is produced for this historical HOLD.
    vectors = []
    assignments = []
    with (base / "test.csv").open() as f:
        for row in csv.DictReader(f):
            if row["decision"] != "REVIEW":
                continue
            image = read(root / row["image"])
            heat = response("patchcore", image, None, model, 127)
            _, score, _, peak = cv2.minMaxLoc(heat)
            if abs(score - float(row["score"])) > 1e-5 or peak != (
                int(row["x"]),
                int(row["y"]),
            ):
                raise ValueError("Recomputed detection differs from published result")
            vector = descriptor(image, peak, heat)
            idx, _ = closest(vector, vectors, 0.78)
            if idx is None:
                idx = len(vectors)
                vectors.append(vector)
            assignments.append((idx + 1, Path(row["image"]).stem))
    labels = {p.stem: p.parent.parent.name for p in source.glob("MT_*/Imgs/exp3_*.jpg")}
    groups = defaultdict(list)
    for group, key in assignments:
        groups[group].append(labels[key])
    return evaluate(groups)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tiles", type=Path)
    parser.add_argument("encoder", type=Path)
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    print(json.dumps(tiles(args.tiles, args.encoder, args.source), indent=2))
