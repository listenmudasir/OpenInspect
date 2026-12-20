"""Offline evidence report. Only selected examples are embedded in the page."""

import base64
import json
from pathlib import Path
import cv2
import numpy as np

from .runtime import evaluate, crop, register


def jpeg(image):
    ok, b = cv2.imencode(".jpg", image, [cv2.IMWRITE_JPEG_QUALITY, 88])
    if not ok:
        raise ValueError("Preview encoding failed")
    return "data:image/jpeg;base64," + base64.b64encode(b).decode("ascii")


def examples(rows):
    groups = {}
    for i, row in enumerate(rows):
        group = row["truth"], row["decision"]
        groups.setdefault(group, []).append(i)
    chosen = []
    for group in [
        ("defect", "REVIEW"),
        ("defect", "CLEAR"),
        ("good", "REVIEW"),
        ("good", "CLEAR"),
    ]:
        candidates = groups.get(group, [])
        if candidates:
            chosen.extend(
                candidates[i]
                for i in np.linspace(
                    0, len(candidates) - 1, min(5, len(candidates)), dtype=int
                )
            )
    return chosen


def report(out, summary, rows, items, config, model):
    previews = []
    for i in examples(rows):
        image, ref = items[i].load()
        score, peak, heat = evaluate(summary["method"], image, ref, config, model)
        if score != rows[i]["score"] or peak != rows[i]["peak_xy"]:
            raise ValueError("Evidence differs from evaluation")
        base, _ = register(image, config, model)
        reference = crop(ref, config) if ref is not None else model["reference"]
        evidence = np.maximum(heat, 0)
        normalized = (
            evidence / max(float(evidence.max()), 1e-6) * 255
        ).clip(0, 255).astype(np.uint8)
        thermal = cv2.applyColorMap(normalized, cv2.COLORMAP_TURBO)
        blend = cv2.addWeighted(
            cv2.cvtColor(base, cv2.COLOR_GRAY2BGR), 0.40, thermal, 0.60, 0
        )
        previews.append(
            dict(
                index=i, capture=jpeg(base), reference=jpeg(reference), heat=jpeg(blend)
            )
        )
    payload = dict(summary=summary, samples=previews, rows=rows)
    template = Path(__file__).with_name("report.html").read_text(encoding="utf-8")
    (out / "index.html").write_text(
        template.replace(
            "/*PAYLOAD*/", json.dumps(payload, allow_nan=False).replace("<", r"\u003c")
        ),
        encoding="utf-8",
    )
