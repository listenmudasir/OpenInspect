"""Fit on good images, rank on validation, and audit one locked recipe on test."""

from contextlib import contextmanager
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
from .learned import fit_bank

from .runtime import (
    load_encoder,
    NAMES,
    crop,
    grid,
    evaluate,
    decide,
    register,
    check_exposure,
)

LEARNED = {"patchcore": "Deep patch memory"}


@contextmanager
def capture_context(item):
    try:
        yield
    except (ValueError, OSError, cv2.error) as exc:
        raise ValueError(f"{item.key}: {exc}") from exc


def fit(items, config):
    rng = np.random.default_rng(512)
    # Bound the template stack; all fit images still contribute to the residuals.
    sample = rng.choice(len(items), min(64, len(items)), replace=False)
    marks = {}
    if "registration" in config:
        anchor = items[0].load()[0]
        for i, (x, y, w, h) in enumerate(config["registration"]["marks"]):
            marks[f"mark_{i}"] = anchor[y : y + h, x : x + w].copy()
    stack = []
    for i in sample:
        with capture_context(items[i]):
            stack.append(register(items[i].load()[0], config, marks)[0])
    ref = np.median(stack, axis=0).astype(np.uint8)
    del stack
    bias, squares = (
        np.zeros_like(ref, dtype=np.float64),
        np.zeros_like(ref, dtype=np.float64),
    )
    patches = []
    for item in items:
        with capture_context(item):
            raw, paired = item.load()
            image, _ = register(raw, config, marks)
            template = crop(paired, config) if config["paired"] else ref
            check_exposure(template)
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
        **marks,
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
    if method == "patchcore":
        keys = ["encoder", "session", "deep_bank"]
    if not paired:
        keys = [*keys, "reference"]
    keys.extend(k for k in model if k.startswith("mark_"))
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
        tuple({**NAMES, **LEARNED}).index(item["method"]),
    )


def measure(items, methods, config, model):
    result = {k: [] for k in methods}
    for i, item in enumerate(items):
        with capture_context(item):
            for method in methods:
                if i == 0:
                    evaluate(method, *item.load(), config, model)
                before_read = perf_counter_ns()
                im, ref = item.load()
                start = perf_counter_ns()
                details = {}
                score, peak, _ = evaluate(method, im, ref, config, model, details)
                end = perf_counter_ns()
                result[method].append(
                    dict(
                        **details,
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
        + ("onnxruntime>=1.20,<2\n" if recipe["method"] == "patchcore" else "")
    )
    # Keep compression outside the checksum so zlib builds cannot affect recipe IDs.
    with ZipFile(folder / "parameters.npz", "w") as archive:
        for key, array in sorted(params.items()):
            if key == "session":
                continue
            buf = BytesIO()
            np.save(buf, array, allow_pickle=False)
            archive.writestr(archive_entry(key + ".npy"), buf.getvalue(), ZIP_STORED)
    recipe["sha256"] = sha256((folder / "parameters.npz").read_bytes()).hexdigest()
    write(folder / "recipe.json", recipe)
    ref = " --references /path/to/templates" if recipe["paired"] else ""
    (folder / "README.txt").write_text(
        "OpenInspect | CPU inspection runner\n\npython -m pip install -r requirements.txt\n"
        "python inspect_image.py /path/to/images" + ref + " --overlays review\n\n"
        "Use 8-bit captures matching recipe.json. Without registration settings, supply aligned images. A REVIEW requires human inspection. "
        "CLEAR only means the score did not exceed the threshold. On ERROR, missing results or timeout, reject the part or stop the line. Use an independent watchdog. "
        "Test-set qualification is not production certification. See inspect_image.py for the MIT license.\n"
    )
    with ZipFile(folder.with_suffix(".zip"), "w") as archive:
        for path in sorted(folder.iterdir()):
            archive.writestr(archive_entry(path.name), path.read_bytes(), ZIP_DEFLATED)


def run(
    root,
    out,
    limits,
    roi=None,
    binary_cutoff=127,
    *,
    fiducials=None,
    max_shift=8,
    min_quality=0.85,
    encoder=None,
    learned_only=False,
):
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
    splits, config, manifest = dataset(root, allow_shift=bool(fiducials))
    if type(binary_cutoff) is not int or not 0 <= binary_cutoff <= 254:
        raise ValueError("Binary cutoff must be an integer from 0 to 254")
    config["binary_cutoff"] = binary_cutoff
    h, w = config["shape"]
    if fiducials:
        if (
            len(fiducials) < 2
            or type(max_shift) is not int
            or not 1 <= max_shift <= 128
            or not 0 < min_quality <= 1
        ):
            raise ValueError(
                "Use at least two marks, max shift 1–128 and correlation in (0,1]"
            )
        for i, (x, y, mw, mh) in enumerate(fiducials):
            if min(x, y) < 0 or min(mw, mh) < 8 or x + mw > w or y + mh > h:
                raise ValueError("Fiducials must fit the anchor and be at least 8 × 8")
            for a, b, c, d in fiducials[:i]:
                if x < a + c and a < x + mw and y < b + d and b < y + mh:
                    raise ValueError("Fiducials must not overlap")
        config["registration"] = dict(
            marks=fiducials, max_shift=max_shift, min_quality=min_quality
        )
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
    methods = dict(NAMES)
    if learned_only and encoder is None:
        raise ValueError("Learned-only evaluation requires --encoder")
    if encoder is not None:
        raw = encoder.read_bytes()
        params["encoder"] = np.frombuffer(raw, dtype=np.uint8)
        version = load_encoder(params)
        params["deep_bank"] = fit_bank(splits["fit"], config, params)
        config["learned"] = dict(
            encoder_sha256=sha256(raw).hexdigest(),
            onnxruntime=version,
            bank_size=len(params["deep_bank"]),
        )
        methods = LEARNED if learned_only else {**methods, **LEARNED}
    scores = measure(splits["validation"], list(methods), config, params)
    trials = []
    for method, rows in scores.items():
        threshold = tune(rows, limits["max_false"])
        val = metrics(rows, threshold)
        trials.append(
            dict(
                method=method,
                name=methods[method],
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
                    *(
                        ["alignment_quality", "dx", "dy", "rotation_deg", "residual_px"]
                        if fiducials
                        else []
                    ),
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
                            *(
                                [
                                    r["alignment_quality"],
                                    *r["shift_xy"],
                                    r["rotation_deg"],
                                    r["residual_px"],
                                ]
                                if fiducials
                                else []
                            ),
                        ]
                    )
    report(out, summary, test, splits["test"], config, selected)
    if status == "QUALIFIED":
        export_runner(out / "runner", dict(**lock, status=status), selected)
    return summary
