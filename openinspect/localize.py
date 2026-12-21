"""CPU inspection with a frozen patch descriptor, normal memory and optional mask supervision."""

import argparse
import csv
from io import BytesIO
from zipfile import ZipFile, ZIP_STORED
from hashlib import sha256
import math
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np

from .data import dataset
from .learned import coreset
from .runtime import check_exposure, classical_response, nearest_distances, read
from .search import (
    archive_entry,
    failures,
    fit_classical,
    metrics,
    partition_validation,
    qualification_failures,
    tune,
    write,
)

VERSION = "dense-v1"
GRID = 40
CHANNELS = 224


def hashfile(path):
    return sha256(path.read_bytes()).hexdigest()


class Encoder:
    def __init__(self, path):
        try:
            import onnxruntime as ort
        except ImportError as exc:
            raise ValueError("Install the learned extra") from exc
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        self.version = ort.__version__
        try:
            self.session = ort.InferenceSession(
                path.read_bytes(),
                sess_options=options,
                providers=["CPUExecutionProvider"],
            )
        except Exception as exc:
            raise ValueError(f"Cannot load trusted encoder: {exc}") from exc
        inputs = self.session.get_inputs()
        if (
            len(inputs) != 1
            or inputs[0].name != "rgb"
            or inputs[0].shape != [1, 3, 320, 320]
        ):
            raise ValueError("Expected the RGB encoder from tools/export_dense.py")

    def __call__(self, image):
        rgb = cv2.resize(image, (320, 320), interpolation=cv2.INTER_AREA)
        tensor = np.ascontiguousarray(
            rgb[:, :, ::-1].transpose(2, 0, 1)[None], dtype=np.float32
        )
        try:
            out = self.session.run(None, {"rgb": tensor})[0]
        except Exception as exc:
            raise ValueError(f"Encoder failed: {exc}") from exc
        if (
            out.shape != (1, GRID, GRID, CHANNELS)
            or out.dtype != np.float32
            or not np.isfinite(out).all()
        ):
            raise ValueError("Invalid dense feature map")
        return out.reshape(GRID * GRID, CHANNELS)


def load(path, shape):
    raw = np.fromfile(path, np.uint8)
    im = cv2.imdecode(raw, cv2.IMREAD_UNCHANGED) if raw.size else None
    if im is None or im.dtype != np.uint8 or list(im.shape[:2]) != shape:
        raise ValueError(f"{path.name}: unreadable, wrong dimensions or not 8-bit")
    if im.ndim == 2:
        check_exposure(im)
        return cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    if im.shape[2] != 3:
        raise ValueError("Use grayscale or three-channel images")
    check_exposure(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY))
    return im


def mask_for(folder, item, shape):
    path = (folder / item.key).with_suffix(".png")
    im = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    if im is None or list(im.shape) != shape or im.dtype != np.uint8:
        raise ValueError(
            f"{item.key}: expected aligned, single-channel 8-bit mask at {path}"
        )
    return im > 0


def learn_head(negative, positive):
    # Equal total mass per class. Ridge shrinks poorly supported directions.
    neg = np.vstack(negative).astype(np.float64)
    pos = np.vstack(positive).astype(np.float64)
    center = (neg.mean(0) + pos.mean(0)) / 2
    a, b = neg - center, pos - center
    gram = (a.T @ a / len(a) + b.T @ b / len(b)) / 2
    w = np.linalg.solve(
        gram + np.eye(gram.shape[0]) * 0.002, (pos.mean(0) - neg.mean(0)) / 2
    )
    return dict(weight=w.astype(np.float32), bias=np.float32(-center @ w))


def train(fit, support, encoder, config, masks):
    baseline, training, _ = fit_classical(fit, support, config, {})
    wanted = {r["image"] for r in training}
    rng = np.random.default_rng(512)
    negatives, positives = [], []
    for item in [*fit, *support]:
        if item.key not in wanted:
            continue
        if item.label == "defect" and masks is None:
            continue
        x = encoder(load(item.path, config["shape"]))
        if item.label == "good":
            negatives.append(x[rng.choice(len(x), 128, replace=False)])
        else:
            mask = mask_for(masks, item, config["shape"])
            cover = cv2.resize(
                mask.astype(np.float32), (GRID, GRID), interpolation=cv2.INTER_AREA
            )
            if cover.max() == 0:
                raise ValueError(f"{item.key}: missing positive mask")
            cells = np.flatnonzero(cover >= min(0.15, float(cover.max()) * 0.5))
            positives.append(x[rng.choice(cells, 64, replace=True)])
    normal = np.vstack(negatives)
    # Annotations must never perturb the normal-only comparator.
    bank_rng = np.random.default_rng(512)
    bank = coreset(
        normal[bank_rng.choice(len(normal), min(4096, len(normal)), replace=False)],
        size=256,
    )
    params = dict(bank=bank, **baseline)
    if positives:
        params.update(learn_head(negatives, positives))
    return params, training


def score(path, method, config, encoder, params):
    if method == "classical":
        im = read(path)
        if list(im.shape) != config["shape"]:
            raise ValueError("Wrong dimensions")
        check_exposure(im)
        value, heat = classical_response(im, params)
    else:
        x = encoder(load(path, config["shape"]))
        if method == "memory":
            scores = nearest_distances(x, params["bank"])
        elif method == "masked":
            scores = np.einsum("ij,j->i", x, params["weight"]) + params["bias"]
        else:
            raise ValueError("Unknown method")
        grid = scores.reshape(GRID, GRID)
        heat = cv2.resize(
            grid, tuple(config["shape"][::-1]), interpolation=cv2.INTER_LINEAR
        )
        value = cv2.minMaxLoc(heat)[1]
    if not math.isfinite(value) or not np.isfinite(heat).all():
        raise ValueError("Non-finite score")
    return float(value), heat


def auroc(rows):
    # Count ties as half, in O(n log n).
    good = np.sort([r["score"] for r in rows if r["truth"] == "good"])
    bad = [r["score"] for r in rows if r["truth"] == "defect"]
    return float(
        np.mean(np.searchsorted(good, bad) + np.searchsorted(good, bad, side="right"))
        / (2 * len(good))
    )


def measure(
    samples, method, config, encoder, params, threshold=None, masks=None, families=None
):
    rows = []
    score(samples[0].path, method, config, encoder, params)
    for item in samples:
        start = perf_counter()
        value, heat = score(item.path, method, config, encoder, params)
        elapsed = (perf_counter() - start) * 1000
        x, y = cv2.minMaxLoc(heat)[3]
        row = dict(
            method=method,
            image=item.key,
            group=item.group,
            truth=item.label,
            score=value,
            x=x,
            y=y,
            read_and_score_ms=elapsed,
        )
        if threshold is not None:
            row.update(
                threshold=threshold,
                decision="REVIEW" if value > threshold else "NO_SIGNAL",
            )
            if item.label == "defect" and masks:
                row["family"] = (families or {}).get(item.key, "unspecified")
                mask = mask_for(masks, item, config["shape"])
                if mask.any():
                    row["peak_hit"] = bool(mask[y, x] and value > threshold)
                    if method != "classical":
                        predicted = heat > np.float64(threshold)
                        row["iou"] = float(
                            np.count_nonzero(predicted & mask)
                            / np.count_nonzero(predicted | mask)
                        )
        rows.append(row)
    return rows


def summarize(rows, threshold):
    # The shared metric helper also computes score-only latency. We only time the full path.
    summary = metrics([dict(r, ms=r["read_and_score_ms"]) for r in rows], threshold)
    summary.pop("p95_ms")
    summary["auroc"] = auroc(rows)
    located = [r for r in rows if "peak_hit" in r]
    if located:
        summary.update(
            masks=len(located), localized_reviews=sum(r["peak_hit"] for r in located)
        )
        if "iou" in located[0]:
            summary["mean_iou"] = float(np.mean([r["iou"] for r in located]))
    families = {}
    for r in rows:
        if "family" not in r:
            continue
        group = families.setdefault(
            r["family"], dict(defects=0, flagged=0, annotated=0, localized=0)
        )
        group["defects"] += 1
        group["flagged"] += int(r["decision"] == "REVIEW")
        group["annotated"] += int("peak_hit" in r)
        group["localized"] += int(r.get("peak_hit", False))
    if families:
        summary["families"] = families
    return summary


def save_rows(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=list(dict.fromkeys(k for r in rows for k in r)),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)


def study(root, encoder_path, out, limits, masks=None):
    if not (
        0 <= limits["max_false"] < 1
        and 0 < limits["min_recall"] <= 1
        and math.isfinite(limits["max_ms"])
        and limits["max_ms"] > 0
    ):
        raise ValueError("Invalid operating limits")
    if out.exists():
        raise ValueError("Use a fresh study directory")
    splits, config, manifest = dataset(root)
    if config["paired"]:
        raise ValueError("Paired references require the main recipe workflow")
    if min(config["shape"]) < 40:
        raise ValueError("Dense inspection requires at least 40 pixels on each axis")
    config["roi"] = [0, 0, *config["shape"][::-1]]
    if len(splits["fit"]) < 3 or any(
        sum(r.label == label for r in splits["test"]) < 3
        for label in ("good", "defect")
    ):
        raise ValueError("Need at least three fit and three test images per test class")
    support, calibration, reason = partition_validation(splits["validation"])
    if reason:
        raise ValueError(reason)
    families = {}
    if masks and (masks / "families.csv").exists():
        with (masks / "families.csv").open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                if row["image"] in families or not row["family"].strip():
                    raise ValueError("Invalid family manifest")
                families[row["image"]] = row["family"].strip()
    if masks:
        keys = [
            (masks / item.key).with_suffix(".png")
            for item in support + splits["test"]
            if item.label == "defect"
        ]
        if len(set(keys)) != len(keys):
            raise ValueError("Defect mask names collide")
    provenance = {r.key: hashfile(r.path) for part in splits.values() for r in part}
    mask_digests = {
        item.key: hashfile((masks / item.key).with_suffix(".png"))
        for item in support
        if masks and item.label == "defect"
    }
    encoder = Encoder(encoder_path)
    params, training = train(splits["fit"], support, encoder, config, masks)
    out.mkdir(parents=True)
    write(out / "manifest.json", manifest)
    write(out / "inputs.json", dict(files=provenance, support_masks=mask_digests))
    save_rows(out / "training.csv", training)
    with ZipFile(out / "model.npz", "w") as archive:
        for key, arr in sorted(params.items()):
            buf = BytesIO()
            np.save(buf, arr, allow_pickle=False)
            archive.writestr(archive_entry(key + ".npy"), buf.getvalue(), ZIP_STORED)
    primary = "masked" if masks else "memory"
    methods = ["classical", "memory"] + (["masked"] if masks else [])
    validation = {}
    calibrated = []
    for method in methods:
        rows = measure(calibration, method, config, encoder, params)
        threshold = tune(rows, limits["max_false"])
        summary = summarize(rows, threshold)
        validation[method] = dict(
            threshold=threshold, metrics=summary, failed=failures(summary, limits)
        )
        calibrated.extend(dict(r, threshold=threshold) for r in rows)
    save_rows(out / "calibration.csv", calibrated)
    lock = dict(
        inputs_sha256=hashfile(out / "inputs.json"),
        training_sha256=hashfile(out / "training.csv"),
        calibration_sha256=hashfile(out / "calibration.csv"),
        version=VERSION,
        config=config,
        limits=limits,
        primary=primary,
        methods=validation,
        model_sha256=hashfile(out / "model.npz"),
        encoder_sha256=hashfile(encoder_path),
        numpy=np.__version__,
        opencv=cv2.__version__,
        onnxruntime=encoder.version,
    )
    write(out / "locked.json", lock)
    if masks and not (masks / "test").exists():
        # Annotations are optional for test, but a supplied test folder must cover every defect.
        test_masks = None
    else:
        test_masks = masks
    test_hashes = {
        item.key: hashfile((test_masks / item.key).with_suffix(".png"))
        for item in splits["test"]
        if test_masks and item.label == "defect"
    }
    results = {}
    records = []
    for method in methods:
        threshold = validation[method]["threshold"]
        rows = measure(
            splits["test"],
            method,
            config,
            encoder,
            params,
            threshold,
            test_masks,
            families,
        )
        summary = summarize(rows, threshold)
        results[method] = dict(
            metrics=summary, failed=qualification_failures(summary, limits)
        )
        records.extend(rows)
    status = (
        "HOLD"
        if validation[primary]["failed"] or results[primary]["failed"]
        else "IMAGE_LIMITS_MET"
    )
    save_rows(out / "test.csv", records)
    if any(
        hashfile(item.path) != provenance[item.key]
        for part in splits.values()
        for item in part
    ):
        raise ValueError("Input changed during evaluation")
    if masks and any(
        hashfile((masks / key).with_suffix(".png")) != value
        for key, value in mask_digests.items()
    ):
        raise ValueError("Support mask changed during evaluation")
    if test_masks and any(
        hashfile((test_masks / key).with_suffix(".png")) != value
        for key, value in test_hashes.items()
    ):
        raise ValueError("Test mask changed during evaluation")
    if hashfile(encoder_path) != lock["encoder_sha256"]:
        raise ValueError("Encoder changed during evaluation")
    result = dict(
        test_masks=test_hashes,
        test_sha256=hashfile(out / "test.csv"),
        status=status,
        primary=primary,
        locked_sha256=hashfile(out / "locked.json"),
        test=results,
    )
    write(out / "results.json", result)
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    modes = cli.add_subparsers(dest="mode", required=True)
    plan = modes.add_parser(
        "plan", help="List validation defect masks to annotate before fitting"
    )
    plan.add_argument("dataset", type=Path)
    fit = modes.add_parser(
        "study", help="Fit and calibrate before auditing the locked comparisons"
    )
    fit.add_argument("dataset", type=Path)
    fit.add_argument("--min-recall", type=float, default=0.90)
    fit.add_argument("--max-false", type=float, default=0.05)
    fit.add_argument("--max-ms", type=float, default=25)
    for command in ("inspect", "replay"):
        p = modes.add_parser(
            command,
            help="Write local review evidence for new captures"
            if command == "inspect"
            else "Check the primary against the complete locked test roster",
        )
        p.add_argument("study", type=Path)
        p.add_argument("source", type=Path)
        p.add_argument("--zones", type=Path)
        p.add_argument("--px-per-mm", type=float)
    for name, p in modes.choices.items():
        if name != "plan":
            p.add_argument("--out", type=Path, required=True)
            p.add_argument("--encoder", type=Path, required=True)
        if name in ("study", "replay"):
            p.add_argument("--masks", type=Path)
    args = cli.parse_args()
    cv2.setNumThreads(1)
    try:
        if args.mode == "plan":
            parts, _, _ = dataset(args.dataset)
            support, _, reason = partition_validation(parts["validation"])
            if reason:
                raise ValueError(reason)
            for item in support:
                if item.label == "defect":
                    print(Path(item.key).with_suffix(".png").as_posix())
            return 0
        if args.mode == "study":
            limits = {
                k: getattr(args, k) for k in ("min_recall", "max_false", "max_ms")
            }
            result = study(args.dataset, args.encoder, args.out, limits, args.masks)
            for name, trial in result["test"].items():
                r = trial["metrics"]
                print(
                    f"{name:12} recall {r['recall']:.1%} · good flagged {r['false_call']:.1%} · AUROC {r['auroc']:.3f} · p95 {r['read_and_score_p95_ms']:.2f} ms"
                )
            print(result["primary"], result["status"], "· offline only")
            return 2 if result["status"] == "HOLD" else 0
        from .local_review import batch

        info = batch(
            args.study,
            args.encoder,
            args.source,
            args.out,
            replay=args.mode == "replay",
            masks=getattr(args, "masks", None),
            zones=args.zones,
            scale=args.px_per_mm,
        )
        print(
            info["study_status"],
            "· offline only",
            info["counts"],
            args.out / "index.html",
        )
        return 1 if info["errors"] else 0
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        cv2.error,
        np.linalg.LinAlgError,
    ) as exc:
        cli.exit(1, f"Cannot complete {args.mode}: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
