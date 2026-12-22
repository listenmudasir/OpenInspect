"""Optional SAM 3 geometric proposals for existing review calls. Read-only study input."""

import argparse
import hashlib
from io import BytesIO
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from openinspect.world_data import capture, digest, mask_data


def propose(mask, peak, segment):
    x, y = peak
    _, ids, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    label = ids[y, x]
    if not label:
        return mask, False
    a, b, w, h, _ = stats[label]
    box = np.array([a + w / 2, b + h / 2, w, h]) / np.array(
        [mask.shape[1], mask.shape[0]] * 2
    )
    candidates = segment(box.tolist())
    best = 0
    selected = None
    target = ids == label
    for proposal in candidates:
        if proposal.shape != mask.shape or not proposal[y, x]:
            continue
        iou = (target & proposal).sum() / (target | proposal).sum()
        if iou >= 0.25 and iou > best:
            selected = proposal
            best = iou
    if selected is None:
        return mask, False
    return (mask & ~target) | selected, True


class Sam:
    def __init__(self, path):
        import torch
        from sam3.model_builder import build_sam3_image_model
        from sam3.model.sam3_image_processor import Sam3Processor

        self.torch = torch
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1048576), b""):
                h.update(chunk)
        self.digest = h.hexdigest()
        self.processor = Sam3Processor(
            build_sam3_image_model(
                checkpoint_path=str(path), load_from_HF=False, device="cuda"
            ),
            device="cuda",
        )

    def __call__(self, image, box, size):
        from PIL import Image

        with (
            self.torch.inference_mode(),
            self.torch.autocast("cuda", dtype=self.torch.bfloat16),
        ):
            state = self.processor.set_image(Image.fromarray(image[:, :, ::-1]))
            prediction = self.processor.add_geometric_prompt(box, True, state)
            return [
                cv2.resize(m[0].astype(np.uint8), size, interpolation=cv2.INTER_NEAREST)
                > 0
                for m in prediction["masks"].cpu().numpy()
            ]


def run(sam, folder, root, masks, out, method):
    out.mkdir(parents=True, exist_ok=False)
    lock = (folder / "lock.json").read_bytes()
    cfg = json.loads(lock)
    raw = json.loads((folder / "raw.json").read_bytes())
    if raw["lock"] != digest(lock) or method == "text":
        raise ValueError("Expected a locked visual comparator")
    threshold = cfg["thresholds"][method]
    tests = [r for r in cfg["roster"] if r["role"] == "test"]
    if len(tests) != len(raw["records"]):
        raise ValueError("Incomplete roster")
    records = []
    for i, (row, score) in enumerate(zip(tests, raw["records"])):
        if row["image"] != score["image"]:
            raise ValueError("Unexpected image")
        if score["scores"][method] <= threshold:
            continue
        blob = (folder / "maps" / f"{i:04}.npz").read_bytes()
        if digest(blob) != score["maps_sha256"]:
            raise ValueError("Wrong map")
        with np.load(BytesIO(blob), allow_pickle=False) as data:
            field = data[method]
        image = capture(root, row)
        before = field > np.float64(threshold)
        start = perf_counter()
        after, replaced = propose(
            before,
            cv2.minMaxLoc(field)[3],
            lambda box: sam(image, box, field.shape[::-1]),
        )
        record = dict(
            image=row["image"],
            changed=bool(replaced and not np.array_equal(before, after)),
            ms=(perf_counter() - start) * 1000,
        )
        if not cv2.imwrite(str(out / f"{i:04}.png"), np.uint8(after) * 255):
            raise OSError("Write failed")
        if row.get("mask"):
            mask, _ = mask_data(row, masks)
            gt = (
                cv2.resize(
                    mask.astype(np.float32),
                    field.shape[::-1],
                    interpolation=cv2.INTER_AREA,
                )
                > 0
            )
            if gt.any():
                for key, m in [("before", before), ("after", after)]:
                    record[key] = float((m & gt).sum() / (m | gt).sum())
        records.append(record)
    result = dict(
        study=raw["lock"], method=method, checkpoint=sam.digest, records=records
    )
    (out / "refine.json").write_text(json.dumps(result, indent=2) + "\n")
    print(
        folder,
        len(records),
        "calls",
        sum(r["changed"] for r in records),
        "changes",
        flush=True,
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("checkpoint", type=Path)
    cli.add_argument(
        "--study",
        nargs=4,
        metavar=("STUDY", "DATA", "MASKS", "OUT"),
        type=Path,
        action="append",
        required=True,
    )
    cli.add_argument("--method", default="bank")
    args = cli.parse_args()
    sam = Sam(args.checkpoint)
    for args_set in args.study:
        run(sam, *args_set, args.method)
