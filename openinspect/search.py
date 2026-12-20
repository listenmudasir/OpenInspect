"""Fit normal recipes, train on validation support, calibrate, then audit on test."""

from contextlib import contextmanager
import csv
from io import BytesIO
from math import exp, fsum, lgamma, log, log1p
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
    classical_features,
    evaluate,
    decide,
    register,
    check_exposure,
)

LEARNED = {"patchcore": "Deep patch memory"}
CLASSICAL_SUPPORT_PREFIX = "openinspect-classical-support-v1:"
QUALIFICATION_CONFIDENCE = 0.95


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


def partition_validation(items):
    by_label = {label: {} for label in ("good", "defect")}
    group_labels = {}
    for item in items:
        previous = group_labels.setdefault(item.group, item.label)
        if previous != item.label:
            raise ValueError(f"Group has conflicting labels: {item.group}")
        by_label[item.label].setdefault(item.group, []).append(item)

    support_groups, calibration_groups = set(), set()
    for label, groups in by_label.items():
        ordered = sorted(
            groups,
            key=lambda group: sha256(
                (CLASSICAL_SUPPORT_PREFIX + group).encode()
            ).hexdigest(),
        )
        if len(ordered) < 6:
            return (
                None,
                None,
                f"Need at least six independent validation groups per class; {label} has {len(ordered)}.",
            )
        midpoint = len(ordered) // 2
        support_groups.update(ordered[:midpoint])
        calibration_groups.update(ordered[midpoint:])

    support = [item for item in items if item.group in support_groups]
    calibration = [item for item in items if item.group in calibration_groups]
    for label in ("good", "defect"):
        if sum(item.label == label for item in support) < 3 or sum(
            item.label == label for item in calibration
        ) < 3:
            return (
                None,
                None,
                f"Group sizes leave fewer than three {label} images in support or calibration.",
            )
    return support, calibration, None


def fit_classical(fit_items, support_items, config, model, max_fit_good=128):
    fit_groups = {}
    for item in fit_items:
        fit_groups.setdefault(item.group, []).append(item)
    ordered_groups = sorted(
        fit_groups,
        key=lambda group: sha256(("openinspect-classical-fit-v1:" + group).encode()).hexdigest(),
    )
    fit_good = [
        min(fit_groups[group], key=lambda item: item.key)
        for group in ordered_groups[:max_fit_good]
    ]
    training = [(item, -1, "fit") for item in fit_good]
    training.extend(
        (item, 1 if item.label == "defect" else -1, "validation")
        for item in support_items
    )
    if not any(label > 0 for _, label, _ in training) or not any(
        label < 0 for _, label, _ in training
    ):
        raise ValueError("Classical supervised model requires both training classes.")

    rows = []
    features = []
    for item, label, source_split in training:
        with capture_context(item):
            image, _ = register(item.load()[0], config, model)
            features.append(classical_features(image))
        rows.append(
            dict(
                source_split=source_split,
                image=item.key,
                group=item.group,
                truth="defect" if label > 0 else "good",
                role="fit-normal" if source_split == "fit" else "validation-support",
            )
        )

    x = np.vstack(features)
    y = np.asarray([label for _, label, _ in training], dtype=np.float64)
    positive = int(np.count_nonzero(y > 0))
    negative = int(np.count_nonzero(y < 0))
    sample_weights = np.where(y > 0, len(y) / (2 * positive), len(y) / (2 * negative))
    center = x.mean(axis=0)
    scale = np.maximum(x.std(axis=0), 1e-3)
    z = (x - center) / scale
    weighted = z * np.sqrt(sample_weights[:, None])
    target = y * np.sqrt(sample_weights)
    dual = np.linalg.solve(weighted @ weighted.T + np.eye(len(y)), target)
    coefficients = weighted.T @ dual
    bias = float(np.average(y - z @ coefficients, weights=sample_weights))
    return (
        dict(
            classical_center=center,
            classical_scale=scale,
            classical_weights=coefficients,
            classical_bias=np.asarray(bias),
        ),
        rows,
        dict(
            fit_good=len(fit_good),
            support=len(support_items),
            support_good=sum(item.label == "good" for item in support_items),
            support_defect=sum(item.label == "defect" for item in support_items),
            training_good=negative,
            training_defect=positive,
        ),
    )


def subset(method, model, paired):
    keys = {"adaptive": ["bias", "spread"], "memory": ["center", "scale", "bank"]}.get(
        method, []
    )
    if method == "classical":
        keys = [
            "classical_center",
            "classical_scale",
            "classical_weights",
            "classical_bias",
        ]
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
        confidence=QUALIFICATION_CONFIDENCE,
        recall_lower_95=clopper_pearson_lower(
            tp, tp + fn, QUALIFICATION_CONFIDENCE
        ),
        false_call_upper_95=clopper_pearson_upper(
            fp, fp + tn, QUALIFICATION_CONFIDENCE
        ),
        p95_ms=float(np.percentile([r["ms"] for r in rows], 95)),
        read_and_score_p95_ms=float(
            np.percentile([r["read_and_score_ms"] for r in rows], 95)
        ),
    )


def _binomial_cdf(k, trials, probability):
    if k < 0:
        return 0.0
    if k >= trials:
        return 1.0
    if probability <= 0:
        return 1.0
    if probability >= 1:
        return 0.0
    log_p = log(probability)
    log_q = log1p(-probability)
    terms = [
        lgamma(trials + 1)
        - lgamma(successes + 1)
        - lgamma(trials - successes + 1)
        + successes * log_p
        + (trials - successes) * log_q
        for successes in range(k + 1)
    ]
    peak = max(terms)
    if peak < -745:
        return 0.0
    return exp(peak) * fsum(exp(term - peak) for term in terms)


def _validate_binomial_counts(successes, trials, confidence):
    if type(successes) is not int or type(trials) is not int:
        raise ValueError("Successes and trials must be integers.")
    if trials < 1 or not 0 <= successes <= trials:
        raise ValueError("Require 0 <= successes <= trials and trials >= 1.")
    if not 0 < confidence < 1:
        raise ValueError("Confidence must be a fraction in (0, 1).")


def clopper_pearson_lower(successes, trials, confidence=QUALIFICATION_CONFIDENCE):
    """Return the one-sided exact binomial lower confidence bound."""
    _validate_binomial_counts(successes, trials, confidence)
    if successes == 0:
        return 0.0
    alpha = 1 - confidence
    low, high = 0.0, 1.0
    for _ in range(64):
        middle = (low + high) / 2
        tail = 1 - _binomial_cdf(successes - 1, trials, middle)
        if tail < alpha:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def clopper_pearson_upper(successes, trials, confidence=QUALIFICATION_CONFIDENCE):
    """Return the one-sided exact binomial upper confidence bound."""
    _validate_binomial_counts(successes, trials, confidence)
    if successes == trials:
        return 1.0
    alpha = 1 - confidence
    low, high = 0.0, 1.0
    for _ in range(64):
        middle = (low + high) / 2
        cdf = _binomial_cdf(successes, trials, middle)
        if cdf > alpha:
            low = middle
        else:
            high = middle
    return (low + high) / 2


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


def qualification_failures(m, limits):
    failed = []
    if m["recall_lower_95"] < limits["min_recall"]:
        failed.append("recall confidence")
    if m["false_call_upper_95"] > limits["max_false"]:
        failed.append("false-call confidence")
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
    params = fit(splits["fit"], config)
    out.mkdir(parents=True)
    write(out / "manifest.json", manifest)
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
    support, calibration = [], splits["validation"]
    training_protocol = dict(status="NOT_USED")
    if "classical" in methods:
        support, calibration, reason = partition_validation(splits["validation"])
        if reason:
            methods.pop("classical")
            support = []
            calibration = splits["validation"]
            training_protocol = dict(status="SKIPPED", reason=reason)
        else:
            learned_params, training_rows, training_counts = fit_classical(
                splits["fit"], support, config, params
            )
            params.update(learned_params)
            training_protocol = dict(
                status="TRAINED",
                algorithm="class-balanced ridge classifier over handcrafted spatial-pyramid features",
                feature_version="spatial-pyramid-8x8-v1",
                support_policy=(
                    "Per-label validation groups sorted by SHA-256 of "
                    f"{CLASSICAL_SUPPORT_PREFIX!r}; first half trains, remainder calibrates."
                ),
                regularization=1.0,
                fit_normal_cap=128,
                **training_counts,
            )
            with (out / "support.csv").open("w", newline="") as stream:
                writer = csv.DictWriter(
                    stream,
                    fieldnames=["source_split", "image", "group", "truth", "role"],
                    lineterminator="\n",
                )
                writer.writeheader()
                writer.writerows(training_rows)
    scores = measure(calibration, list(methods), config, params)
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
    lock = dict(
        method=chosen,
        threshold=threshold,
        limits=limits,
        qualification=dict(
            confidence=QUALIFICATION_CONFIDENCE,
            sidedness="one-sided",
            interval="Clopper-Pearson exact binomial",
        ),
        training_protocol=training_protocol,
        **config,
    )
    write(out / "locked.json", lock)
    selected = subset(chosen, params, config["paired"])
    test = measure(splits["test"], [chosen], config, selected)[chosen]
    audit = metrics(test, threshold)
    issues = qualification_failures(audit, limits)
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
        calibration_size=len(calibration),
        supervised_training=training_protocol,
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
        counts = {k: audit[k] for k in ("tp", "fn", "fp", "tn")}
        export_runner(out / "runner", dict(**lock, status=status, test_counts=counts), selected)
    return summary
