"""Offline dense study replay and batch evidence. No line control or model export."""

import csv
from html import escape
import json
import math
from time import perf_counter

import cv2
import numpy as np

from .localize import Encoder, VERSION, hashfile, load, mask_for, score
from .compare import audit
from .data import Sample
from .search import write


def zone_plan(path, shape):
    h, w = shape
    if path is None:
        return {"frame": [0, 0, w, h]}
    zones = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(zones, dict) or not zones:
        raise ValueError("Expected a nonempty object of named zones")
    for name, rect in zones.items():
        if (
            not name.strip()
            or not isinstance(rect, list)
            or len(rect) != 4
            or any(type(v) is not int for v in rect)
        ):
            raise ValueError(f"Invalid zone {name}")
        x, y, dx, dy = rect
        if min(x, y) < 0 or min(dx, dy) < 1 or x + dx > w or y + dy > h:
            raise ValueError(f"Zone outside image: {name}")
    return zones


def regions(mask, zones, px_per_mm):
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n > 4097:
        raise ValueError("Too many response regions")
    membership = [[] for _ in range(n)]
    counts = {}
    for name, (x, y, w, h) in zones.items():
        patch = labels[y : y + h, x : x + w]
        counts[name] = int(np.count_nonzero(patch))
        for index in np.unique(patch):
            if index:
                membership[index].append(name)
    findings = []
    for i in range(1, n):
        x, y, w, h, area = map(int, stats[i])
        row = dict(x=x, y=y, width=w, height=h, area_px=area, zones=membership[i])
        if px_per_mm is not None:
            row.update(
                width_mm=w / px_per_mm,
                height_mm=h / px_per_mm,
                area_mm2=area / px_per_mm**2,
            )
        findings.append(row)
    return counts, sorted(findings, key=lambda r: -r["area_px"])


class Localizer:
    """One warm inference session per batch. Load only trusted, local study files."""

    def __init__(self, folder, encoder_path):
        self.folder = folder
        self.summary = json.loads((folder / "results.json").read_text())
        self.study_id = hashfile(folder / "locked.json")
        if self.summary["locked_sha256"] != self.study_id:
            raise ValueError("Study lock mismatch")
        self.lock = json.loads((folder / "locked.json").read_text())
        if (
            self.lock["version"] != VERSION
            or hashfile(encoder_path) != self.lock["encoder_sha256"]
        ):
            raise ValueError("Wrong encoder or study version")
        path = folder / "model.npz"
        if hashfile(path) != self.lock["model_sha256"]:
            raise ValueError("Study parameter digest mismatch")
        if (
            hashfile(folder / "inputs.json") != self.lock["inputs_sha256"]
            or hashfile(folder / "test.csv") != self.summary["test_sha256"]
        ):
            raise ValueError("Study evidence digest mismatch")
        audit(folder)
        self.inputs = json.loads((folder / "inputs.json").read_text())["files"]
        self.method = self.lock["primary"]
        if self.method not in ("memory", "masked"):
            raise ValueError("Expected a dense primary")
        self.threshold = self.lock["methods"][self.method]["threshold"]
        if not math.isfinite(self.threshold):
            raise ValueError("Invalid threshold")
        self.config = self.lock["config"]
        with np.load(path, allow_pickle=False) as z:
            self.params = {
                k: z[k]
                for k in (["bank"] if self.method == "memory" else ["weight", "bias"])
            }
        self.encoder = Encoder(encoder_path)

    def predict(self, path):
        return score(path, self.method, self.config, self.encoder, self.params)


def render(path, picture, mask, truth, peak, zones):
    view = picture.copy()
    selected = mask > 0
    view[selected] = np.uint8(view[selected] * 0.42 + np.array([20, 126, 250]) * 0.58)
    for name, (x, y, w, h) in zones.items():
        cv2.rectangle(view, (x, y), (x + w - 1, y + h - 1), (244, 196, 41), 1)
        cv2.putText(
            view, name[:35], (x + 4, y + 16), 0, 0.44, (244, 196, 41), 1, cv2.LINE_AA
        )
    if truth is not None:
        contours, _ = cv2.findContours(
            np.uint8(truth), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
        )
        cv2.drawContours(view, contours, -1, (216, 49, 244), 2)
    if selected.any():
        cv2.drawMarker(view, peak, (20, 245, 249), cv2.MARKER_CROSS, 15, 2)
    if not cv2.imwrite(str(path), view):
        raise OSError("Evidence write failed")


def report(out, info, rows):
    cards = []
    for i, row in enumerate(rows):
        name = escape(row["image"])
        if row["status"] == "ERROR":
            cards.append(
                f"<article><strong>ERROR · {name}</strong><p>{escape(row['error'])}</p></article>"
            )
            continue
        detail = f"{row['score']:.5f} / {info['threshold']:.5f} · {len(row['regions'])} regions"
        if row.get("label"):
            detail += " · Label " + escape(row["label"])
        if "iou" in row:
            detail += f" · Mask IoU {row['iou']:.1%}"
        cards.append(
            f'<article><a href="{i:05}.png"><img loading="lazy" alt="Inspection evidence" src="{i:05}.png"></a><strong>{row["status"]} · {name}</strong><p>{detail}</p></article>'
        )
    page = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OpenInspect · Local review</title><style>
body{font:15px/1.5 system-ui;color:#173245;background:#eff4f6;margin:3vw}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,355px),1fr));gap:18px}
article{background:white;padding:14px;border-radius:10px;overflow-wrap:anywhere}
img{width:100%;display:block;margin-bottom:12px}p{margin-top:6px}
</style><h1>OpenInspect · Offline review</h1>"""
    page += f"<p>Study <b>{escape(info['study_status'])}</b> · {len(rows)} images · {info['errors']} errors · No authority to release parts.</p>"
    page += "<p>Orange shows response above threshold. Magenta outlines independent masks when supplied. Cyan marks reporting zones. Click for native resolution. Scores are shown beside the cutoff.</p><main>"
    (out / "index.html").write_text(
        page + "".join(cards) + "</main></html>", encoding="utf-8"
    )


def batch(
    study, encoder, source, out, *, replay=False, masks=None, zones=None, scale=None
):
    if scale is not None and not 0.001 <= scale <= 1e6:
        raise ValueError("Invalid pixels per mm")
    engine = Localizer(study, encoder)
    plan = zone_plan(zones, engine.config["shape"])
    expected = {}
    if replay:
        with (study / "test.csv").open(encoding="utf-8", newline="") as stream:
            for row in csv.DictReader(stream):
                if row["method"] != engine.method:
                    continue
                key = row["image"]
                if key in expected or not (source / key).resolve().is_relative_to(
                    source.resolve()
                ):
                    raise ValueError("Invalid replay roster")
                expected[key] = row
        totals = engine.summary["test"][engine.method]["metrics"]
        if len(expected) != sum(totals[k] for k in ("tp", "fp", "fn", "tn")):
            raise ValueError("Incomplete test roster")
        paths = list(expected)
    else:
        if masks:
            raise ValueError("Masks use the labeled replay layout")
        paths = sorted(p.name for p in source.iterdir() if p.is_file())
    if not paths:
        raise ValueError("No captures")
    out.mkdir(parents=True, exist_ok=False)
    info = dict(
        study_id=engine.study_id,
        study_status=engine.summary["status"],
        method=engine.method,
        threshold=engine.threshold,
        zones=plan,
        px_per_mm=scale,
        mode="replay" if replay else "offline",
        errors=0,
    )
    rows = []
    with (out / "records.jsonl").open("x", encoding="utf-8") as stream:
        for i, key in enumerate(paths):
            path = source / key
            try:
                digest = hashfile(path)
                if replay and digest != engine.inputs[key]:
                    raise ValueError("Replay input digest mismatch")
                start = perf_counter()
                value, heat = engine.predict(path)
                elapsed = (perf_counter() - start) * 1000
                peak = cv2.minMaxLoc(heat)[3]
                mask = np.uint8(heat > np.float64(engine.threshold)) * 255
                decision = "REVIEW" if value > engine.threshold else "NO_SIGNAL"
                counts, blobs = regions(mask, plan, scale)
                row = dict(
                    image=key,
                    sha256=digest,
                    status=decision,
                    score=value,
                    peak=peak,
                    read_and_score_ms=elapsed,
                    zone_pixels=counts,
                    regions=blobs,
                )
                truth = None
                if replay:
                    original = expected[key]
                    row["label"] = original["truth"]
                    if (
                        decision != original["decision"]
                        or tuple(map(int, (original["x"], original["y"]))) != peak
                        or not math.isclose(
                            value, float(original["score"]), abs_tol=1e-5, rel_tol=1e-5
                        )
                    ):
                        raise ValueError("Replay disagrees with locked test evidence")
                    if masks and original["truth"] == "defect":
                        expected_mask = engine.summary["test_masks"].get(key)
                        if (
                            expected_mask
                            and hashfile((masks / key).with_suffix(".png"))
                            != expected_mask
                        ):
                            raise ValueError("Replay mask digest mismatch")
                        sample = Sample(path, None, "defect", key, original["group"])
                        gt = mask_for(masks, sample, engine.config["shape"])
                        if gt.any():
                            truth = gt
                            row["iou"] = float(
                                np.count_nonzero((mask > 0) & gt)
                                / np.count_nonzero((mask > 0) | gt)
                            )
                image = load(path, engine.config["shape"])
                if hashfile(path) != digest:
                    raise ValueError("Capture changed during inspection")
                render(out / f"{i:05}.png", image, mask, truth, peak, plan)
                if not cv2.imwrite(str(out / f"{i:05}-mask.png"), mask):
                    raise OSError("Mask write failed")
            except (ValueError, OSError, cv2.error) as exc:
                row = dict(image=key, status="ERROR", error=str(exc))
                info["errors"] += 1
            stream.write(json.dumps(row, allow_nan=False) + "\n")
            stream.flush()
            rows.append(row)
    info["counts"] = {
        s: sum(r["status"] == s for r in rows) for s in ("REVIEW", "NO_SIGNAL", "ERROR")
    }
    report(out, info, rows)
    write(out / "batch.json", info)
    return info
