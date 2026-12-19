"""Fit on good images, rank on validation, and audit one locked recipe on test."""

import csv
from io import BytesIO
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED, ZIP_STORED
from hashlib import sha256
import json
from pathlib import Path
import shutil
from time import perf_counter_ns

import cv2
import numpy as np

from .data import dataset
from .runtime import NAMES, crop, grid, evaluate, decide


def fit(items, config):
    rng = np.random.default_rng(512)
    # Bound the template stack; all fit images still contribute to the residuals.
    sample = rng.choice(len(items), min(64, len(items)), replace=False)
    ref = np.median([crop(items[i].load()[0], config) for i in sample], axis=0).astype(
        np.uint8
    )
    bias, squares = (
        np.zeros_like(ref, dtype=np.float64),
        np.zeros_like(ref, dtype=np.float64),
    )
    patches = []
    for item in items:
        raw, paired = item.load()
        image = crop(raw, config)
        if np.ptp(image) < 3:
            raise ValueError(f"Flat fit image: {item.key}")
        template = crop(paired, config) if config["paired"] else ref
        if np.ptp(template) < 3:
            raise ValueError("Flat reference. Check alignment or use a different ROI.")
        residual = image.astype(float) - template
        bias += residual
        squares += residual**2
        rows = grid(image)
        patches.append(rows[rng.choice(len(rows), 64, replace=False)])
    bias /= len(items)
    spread = np.sqrt(np.maximum(squares / len(items) - bias**2, 0) + 25)
    table = np.vstack(patches)
    center, scale = table.mean(0), np.maximum(table.std(0), 1)
    bank = table[rng.choice(len(table), min(1024, len(table)), replace=False)]
    return dict(
        reference=ref,
        bias=bias.astype(np.float32),
        spread=spread.astype(np.float32),
        center=center,
        scale=scale,
        bank=(bank - center) / scale,
    )


def subset(method, model, paired):
    keys = {"adaptive": ["bias", "spread"], "memory": ["center", "scale", "bank"]}.get(
        method, []
    )
    if not paired:
        keys = [*keys, "reference"]
    return {name: model[name] for name in keys}


def metrics(rows, threshold):
    tp = fp = tn = fn = 0
    for r in rows:
        hit = r["score"] > threshold
        if r["truth"] == "defect":
            tp += int(hit)
            fn += int(not hit)
        else:
            fp += int(hit)
            tn += int(not hit)
    return dict(
        tp=tp,
        fp=fp,
        tn=tn,
        fn=fn,
        recall=tp / (tp + fn),
        false_call=fp / (fp + tn),
        p95_ms=float(np.percentile([r["ms"] for r in rows], 95)),
        read_and_score_p95_ms=float(
            np.percentile([r["read_and_score_ms"] for r in rows], 95)
        ),
    )


def tune(rows, max_false):
    # Use the smallest observed good score cutoff that stays within budget,
    # then move upward only while retaining the same number of true positives.
    good = sorted(r["score"] for r in rows if r["truth"] == "good")
    threshold = good[len(good) - 1 - int(max_false * len(good))]
    above = [
        r["score"] for r in rows if r["truth"] == "defect" and r["score"] > threshold
    ]
    if not above:
        return good[-1]
    upper = min(above)
    lower = max(v for v in good if v < upper)
    # A rounded midpoint may equal the upper endpoint for adjacent floats.
    midpoint = lower + (upper - lower) / 2
    return midpoint if midpoint < upper else lower


def failures(m, limits):
    failed = []
    if m["recall"] < limits["min_recall"]:
        failed.append("recall")
    if m["false_call"] > limits["max_false"]:
        failed.append("false calls")
    if m["read_and_score_p95_ms"] > limits["max_ms"]:
        failed.append("latency")
    return failed


def rank(item):
    m = item["validation"]
    return (
        bool(item["failed"]),
        -m["recall"],
        m["false_call"],
        tuple(NAMES).index(item["method"]),
    )


def measure(items, methods, config, model):
    result = {k: [] for k in methods}
    for i, item in enumerate(items):
        for method in methods:
            if i == 0:
                evaluate(method, *item.load(), config, model)
            before_read = perf_counter_ns()
            im, ref = item.load()
            start = perf_counter_ns()
            score, peak, _ = evaluate(method, im, ref, config, model)
            end = perf_counter_ns()
            result[method].append(
                dict(
                    image=item.key,
                    group=item.group,
                    truth=item.label,
                    score=score,
                    peak_xy=peak,
                    ms=(end - start) / 1e6,
                    read_and_score_ms=(end - before_read) / 1e6,
                )
            )
    return result


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def archive_entry(name):
    info = ZipInfo(name)  # Fixed timestamp, including on non-Unix hosts.
    info.create_system = 3  # Unix mode bits
    info.external_attr = 0o644 << 16
    return info


def export_runner(folder, recipe, params):
    folder.mkdir()
    source = Path(__file__).with_name("runtime.py")
    shutil.copyfile(source, folder / "inspect_image.py")
    (folder / "requirements.txt").write_text(
        "numpy>=1.26,<3\nopencv-python-headless>=4.9,<5\n"
    )
    # Keep compression outside the checksum so zlib builds cannot affect recipe IDs.
    with ZipFile(folder / "parameters.npz", "w") as archive:
        for key, array in sorted(params.items()):
            buf = BytesIO()
            np.save(buf, array, allow_pickle=False)
            archive.writestr(archive_entry(key + ".npy"), buf.getvalue(), ZIP_STORED)
    recipe["sha256"] = sha256((folder / "parameters.npz").read_bytes()).hexdigest()
    write(folder / "recipe.json", recipe)
    ref = " --references /path/to/templates" if recipe["paired"] else ""
    (folder / "README.txt").write_text(
        "OpenInspect | CPU inspection runner\n\npython -m pip install -r requirements.txt\n"
        "python inspect_image.py /path/to/images" + ref + " --overlays review\n\n"
        "Use registered 8-bit images matching recipe.json. A REVIEW requires human inspection. "
        "CLEAR only means the score did not exceed the threshold. ERROR must stop downstream use. "
        "Test-set qualification is not production certification.\n"
    )
    with ZipFile(folder.with_suffix(".zip"), "w") as archive:
        for path in sorted(folder.iterdir()):
            archive.writestr(archive_entry(path.name), path.read_bytes(), ZIP_DEFLATED)


def run(root, out, limits, roi=None, binary_cutoff=127):
    from .report import report

    if out.exists():
        raise ValueError("Choose a fresh output directory to avoid stale exports.")
    if out.resolve().is_relative_to(root.resolve()):
        raise ValueError("Output must be outside the input dataset.")
    if not (
        0 < limits["min_recall"] <= 1
        and 0 <= limits["max_false"] < 1
        and 0 < limits["max_ms"] < float("inf")
    ):
        raise ValueError(
            "Invalid limits. Use fractions for recall and false calls, milliseconds for latency."
        )
    cv2.setNumThreads(1)
    splits, config, manifest = dataset(root)
    if type(binary_cutoff) is not int or not 0 <= binary_cutoff <= 254:
        raise ValueError("Binary cutoff must be an integer from 0 to 254")
    config["binary_cutoff"] = binary_cutoff
    h, w = config["shape"]
    x, y, rw, rh = roi or (0, 0, w, h)
    if min(rw, rh) < 32 or min(x, y) < 0 or x + rw > w or y + rh > h:
        raise ValueError("ROI must fit the frame and cover at least 32 by 32 pixels.")
    config["roi"] = [x, y, rw, rh]
    if len(splits["fit"]) < 3:
        raise ValueError("At least three known-good fit captures are required.")
    for split in ("validation", "test"):
        for label in ("good", "defect"):
            if sum(s.label == label for s in splits[split]) < 3:
                raise ValueError(f"At least three {label} images needed for {split}")
    out.mkdir(parents=True)
    write(out / "manifest.json", manifest)
    params = fit(splits["fit"], config)
    scores = measure(splits["validation"], list(NAMES), config, params)
    trials = []
    for method, rows in scores.items():
        threshold = tune(rows, limits["max_false"])
        val = metrics(rows, threshold)
        trials.append(
            dict(
                method=method,
                name=NAMES[method],
                threshold=threshold,
                validation=val,
                failed=failures(val, limits),
            )
        )
    trials.sort(key=rank)
    winner = trials[0]
    chosen = winner["method"]
    threshold = winner["threshold"]
    lock = dict(method=chosen, threshold=threshold, limits=limits, **config)
    write(out / "locked.json", lock)
    selected = subset(chosen, params, config["paired"])
    test = measure(splits["test"], [chosen], config, selected)[chosen]
    audit = metrics(test, threshold)
    issues = failures(audit, limits)
    status = "HOLD" if winner["failed"] or issues else "QUALIFIED"
    for r in test:
        r["decision"] = decide(r["score"], threshold)
    summary = dict(
        **lock,
        status=status,
        trials=trials,
        test=audit,
        failed_test=issues,
        sizes={k: len(v) for k, v in splits.items()},
        dataset=root.name,
        opencv=cv2.__version__,
        numpy=np.__version__,
    )
    write(out / "results.json", summary)
    for name, data in [("validation", scores), ("test", {chosen: test})]:
        with (out / (name + ".csv")).open("w", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(
                [
                    "method",
                    "image",
                    "group",
                    "truth",
                    "score",
                    "threshold",
                    "decision",
                    "x",
                    "y",
                    "ms",
                    "read_and_score_ms",
                ]
            )
            for method, rows in data.items():
                t = next(v["threshold"] for v in trials if v["method"] == method)
                for r in rows:
                    writer.writerow(
                        [
                            method,
                            r["image"],
                            r["group"],
                            r["truth"],
                            r["score"],
                            t,
                            decide(r["score"], t),
                            *r["peak_xy"],
                            r["ms"],
                            r["read_and_score_ms"],
                        ]
                    )
    report(out, summary, test, splits["test"], config, selected)
    if status == "QUALIFIED":
        export_runner(out / "runner", dict(**lock, status=status), selected)
    return summary
