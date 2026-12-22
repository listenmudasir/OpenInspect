"""Calibrate independently and lock spatial scores before testing."""

from pathlib import Path
import json
from time import perf_counter

import cv2
import numpy as np

from .backend import InspectionBackend
from .foundation import Frozen, SIZE
from .teach import cutoff, decode
from .world_data import capture, digest, validate


def save(path, item):
    path.write_text(json.dumps(item, indent=2, allow_nan=False) + "\n", encoding="utf8")


def summary(field):
    if field.shape != (SIZE, SIZE) or not np.isfinite(field).all():
        raise ValueError("Invalid response")
    k = int(np.ceil(0.01 * field.size))
    return float(np.partition(field.ravel(), -k)[-k:].mean(dtype=np.float64))


def prepare_model(
    engine: InspectionBackend, root, refs, normal: str, defect: str
):
    paired = any(r.get("pair") for r in refs)
    bank = {r["image"]: capture(root, r) for r in refs if r["role"] == "reference"}
    engine.prepare(list(bank.values()), normal, defect)
    return paired, bank


def compute(
    engine: InspectionBackend, root, row, paired, bank, normal: str, defect: str
):
    start = perf_counter()
    frame = capture(root, row)
    if paired:
        engine.prepare([bank[row["pair"]]], normal, defect)
    fields = engine.maps(frame)
    scores = {key: summary(value) for key, value in fields.items()}
    elapsed = (perf_counter() - start) * 1000
    return scores, fields, elapsed


def study(
    engine: InspectionBackend,
    root,
    rows,
    out,
    normal="",
    defect="",
    masks=None,
    alpha=0.05,
    stress=False,
):
    if out.exists():
        raise ValueError("Use a fresh study directory")
    roster = validate(root, rows, masks)
    paired, bank = prepare_model(engine, root, roster, normal, defect)
    cal = [r for r in roster if r["role"] == "calibration"]
    if not cal:
        raise ValueError("Missing normal calibration views")
    examples = []
    for r in cal:
        scores, _, _ = compute(engine, root, r, paired, bank, normal, defect)
        examples.append(dict(image=r["image"], scores=scores))
    thresholds = {
        m: cutoff([item["scores"][m] for item in examples], alpha) for m in scores
    }
    out.mkdir(parents=True)
    path = out / "lock.json"
    cfg = dict(
        version=1,
        backend=engine.info,
        normal=normal,
        defect=defect,
        alpha=alpha,
        roster=roster,
        calibration=examples,
        thresholds=thresholds,
        opencv=cv2.__version__,
        numpy=np.__version__,
        resolution=SIZE,
        paired=paired,
    )
    save(path, cfg)
    lock = digest(path.read_bytes())
    evidence = out / "maps"
    evidence.mkdir()
    results = []
    for i, row in enumerate(r for r in roster if r["role"] == "test"):
        scores, fields, ms = compute(engine, root, row, paired, bank, normal, defect)
        if scores.keys() != thresholds.keys():
            raise ValueError("Changed methods")
        record = dict(image=row["image"], ms=ms, scores=scores)
        target = evidence / f"{i:04}.npz"
        np.savez(target, **fields)
        record["maps_sha256"] = digest(target.read_bytes())
        results.append(record)
    save(out / "raw.json", dict(lock=lock, records=results))
    if stress:
        changes = []
        for row in cal[:10]:
            im = capture(root, row)
            h, w = im.shape[:2]
            for kind, img in [
                ("brightness", cv2.convertScaleAbs(im, alpha=1.15)),
                ("blur", cv2.GaussianBlur(im, (0, 0), 2)),
                (
                    "rotation",
                    cv2.warpAffine(
                        im,
                        cv2.getRotationMatrix2D((w / 2, h / 2), 5, 1),
                        (w, h),
                        borderMode=cv2.BORDER_REFLECT_101,
                    ),
                ),
                (
                    "scale",
                    cv2.warpAffine(
                        im,
                        cv2.getRotationMatrix2D((w / 2, h / 2), 0, 1.1),
                        (w, h),
                        borderMode=cv2.BORDER_REFLECT_101,
                    ),
                ),
            ]:
                if paired:
                    engine.prepare([bank[row["pair"]]], normal, defect)
                changes.append(
                    dict(
                        image=row["image"],
                        change=kind,
                        scores={k: summary(v) for k, v in engine.maps(img).items()},
                    )
                )
        save(out / "stress.json", changes)
    return lock


def reader(path):
    return json.loads(path.read_bytes())


def inspect(
    engine: InspectionBackend, root, folder, incoming, out, method="bank", pair=None
):
    """Apply a previously locked study to new, unlabeled local files."""
    from .local_review import regions, render, report
    from .teach import fingerprint

    cfg = reader(folder / "lock.json")
    lock = digest((folder / "lock.json").read_bytes())
    if reader(folder / "raw.json")["lock"] != lock or cfg["version"] != 1:
        raise ValueError("Study lock mismatch")
    if (
        engine.info["models"] != cfg["backend"]["models"]
        or method not in cfg["thresholds"]
    ):
        raise ValueError("Wrong encoder or method")
    if method == "text" and "bank" in cfg["thresholds"]:
        raise ValueError(
            "In joint mode the text signal can only annotate a visual decision"
        )
    threshold = cfg["thresholds"][method]
    if threshold != cutoff(
        [r["scores"][method] for r in cfg["calibration"]], cfg["alpha"]
    ):
        raise ValueError("Cutoff mismatch")
    paired, refs = prepare_model(
        engine, root, cfg["roster"], cfg["normal"], cfg["defect"]
    )
    if paired:
        if pair not in refs:
            raise ValueError("Select an enrolled reference with --pair")
        engine.prepare([refs[pair]], cfg["normal"], cfg["defect"])
    elif pair:
        raise ValueError("Study is unpaired")
    paths = sorted(p for p in incoming.iterdir() if p.is_file())
    if not paths:
        raise ValueError("No input files")
    out.mkdir(parents=True, exist_ok=False)
    info = dict(
        study_id=lock,
        method=method,
        threshold=threshold,
        study_status="SHADOW ONLY",
        product=cfg["roster"][0]["product"],
        pair=pair,
        backend=engine.info,
        errors=0,
    )
    seen = {fingerprint(frame) for frame in refs.values()}
    originals = {r["sha256"] for r in cfg["roster"] if r["role"] != "test"}
    records = []
    with (out / "records.jsonl").open("x", encoding="utf8") as f:
        for i, path in enumerate(paths):
            row = dict(image=path.name, status="ERROR", study=lock)
            try:
                start = perf_counter()
                raw = path.read_bytes()
                row["sha256"] = digest(raw)
                image = decode(raw)
                mark = fingerprint(image)
                if row["sha256"] in originals or mark in seen:
                    raise ValueError("Duplicate or enrolled image")
                seen.add(mark)
                fields = engine.maps(image)
                scores = {k: summary(v) for k, v in fields.items()}
                value = scores[method]
                flag = value > threshold
                elapsed = 1000 * (perf_counter() - start)
                h, w = image.shape[:2]
                responses = cv2.resize(fields[method], (w, h))
                peak = cv2.minMaxLoc(responses)[3]
                mask = np.uint8((responses > np.float64(threshold)) & flag) * 255
                _, blobs = regions(mask, {}, None)
                render(out / f"{i:05}.png", image, mask, None, peak, {})
                if not cv2.imwrite(str(out / f"{i:05}-mask.png"), mask):
                    raise OSError("Mask write failed")
                tail = (
                    1 + sum(c["scores"][method] >= value for c in cfg["calibration"])
                ) / (1 + len(cfg["calibration"]))
                row.update(
                    status="REVIEW" if flag else "NO_SIGNAL",
                    score=value,
                    scores=scores,
                    threshold=threshold,
                    peak=peak,
                    regions=blobs,
                    normal_tail_rank=tail,
                    read_and_score_ms=elapsed,
                )
                if "text" in scores:
                    row["prompt_contrast"] = dict(
                        normal=cfg["normal"],
                        defect=cfg["defect"],
                        score=scores["text"],
                        advisory=True,
                    )
            except (ValueError, RuntimeError, cv2.error, OSError) as exc:
                row.update(status="ERROR", error=str(exc))
                info["errors"] += 1
            records.append(row)
            f.write(json.dumps(row, allow_nan=False) + "\n")
            f.flush()
    info["counts"] = {
        s: sum(r["status"] == s for r in records)
        for s in ("REVIEW", "NO_SIGNAL", "ERROR")
    }
    save(out / "batch.json", info)
    report(out, info, records)
    return info


def main(argv=None):
    import argparse
    from .world_data import folders, read_manifest
    from .world_metrics import evaluate

    cli = argparse.ArgumentParser(description=__doc__)
    sub = cli.add_subparsers(dest="action", required=True)
    local = sub.add_parser(
        "studio", help="Local visual and text ranking with no target labels"
    )
    local.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    local.add_argument("--download", action="store_true")
    local.add_argument("--no-browser", action="store_true")
    fit = sub.add_parser("study", help="Freeze thresholds and audit a product")
    fit.add_argument("--manifest", type=Path)
    fit.add_argument("--product", default="product")
    fit.add_argument("--shots", type=int, choices=range(1, 9), default=4)
    fit.add_argument("--mode", choices=["vision", "text", "both"], default="vision")
    fit.add_argument("--normal", default="")
    fit.add_argument("--defect", default="")
    fit.add_argument("--masks", type=Path)
    fit.add_argument("--alpha", type=float, default=0.05)
    fit.add_argument("--stress", action="store_true")
    fit.add_argument("--adaptive", action="store_true")
    run = sub.add_parser("inspect", help="Review a new batch using a frozen study")
    run.add_argument("study", type=Path)
    run.add_argument("incoming", type=Path)
    run.add_argument(
        "--method",
        choices=["one", "bank", "coarse", "fusion", "text", "relative", "adaptive"],
    )
    run.add_argument("--pair")
    scan = sub.add_parser(
        "rank", help="Prioritize unlabeled captures without fitting a threshold"
    )
    scan.add_argument("incoming", type=Path)
    scan.add_argument("--reference", action="append", type=Path, default=[])
    scan.add_argument("--normal", default="")
    scan.add_argument("--defect", default="")
    scan.add_argument("--out", type=Path, required=True)
    scan.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    scan.add_argument("--download", action="store_true")
    for p in (fit, run):
        p.add_argument("data", type=Path)
        p.add_argument("--out", type=Path, required=True)
        p.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
        p.add_argument(
            "--download",
            action="store_true",
            help="Allow fetching missing pinned weights",
        )
    args = cli.parse_args(argv)
    cv2.setNumThreads(1)
    try:
        if args.action == "studio":
            from .world_studio import serve

            serve(args.device, args.download, args.no_browser)
            return 0
        if args.action == "rank":
            from .world_rank import rank

            language = bool(args.normal or args.defect)
            if (not language and not args.reference) or (
                language and not (args.normal and args.defect)
            ):
                raise ValueError("Provide references, or both --normal and --defect")
            engine = Frozen(args.device, bool(args.reference), language, args.download)
            result = rank(
                engine,
                args.incoming,
                args.reference,
                args.out,
                args.normal,
                args.defect,
            )
            print("UNCALIBRATED", args.out / "index.html")
            return int(any(r["status"] == "ERROR" for r in result["records"]))
        if args.action == "study":
            language = args.mode != "vision"
            vision = args.mode != "text"
            if language and (not args.normal or not args.defect):
                raise ValueError("Set --normal and --defect")
            rows = (
                read_manifest(args.manifest)
                if args.manifest
                else folders(
                    args.data, args.product, args.shots if vision else 0, args.masks
                )
            )
            if not vision and any(r["role"] == "reference" for r in rows):
                raise ValueError("Text-only mode does not take references")
        else:
            from .foundation import DINO, SIGLIP

            models = reader(args.study / "lock.json")["backend"]["models"]
            vision, language = DINO[0] in models, SIGLIP[0] in models
        adaptive = (
            args.adaptive
            if args.action == "study"
            else reader(args.study / "lock.json")["backend"].get("adaptive", False)
        )
        engine = Frozen(args.device, vision, language, args.download, adaptive)
        if args.action == "study":
            study(
                engine,
                args.data,
                rows,
                args.out,
                args.normal,
                args.defect,
                args.masks,
                args.alpha,
                args.stress,
            )
            result = evaluate(args.out, args.masks or args.data)
            print(
                json.dumps(
                    {k: v for k, v in result.items() if k != "records"}, indent=2
                )
            )
        else:
            result = inspect(
                engine,
                args.data,
                args.study,
                args.incoming,
                args.out,
                args.method or ("bank" if vision else "text"),
                args.pair,
            )
            print("SHADOW ONLY", result["counts"], args.out / "index.html")
            if result["errors"]:
                return 1
        return 0
    except (
        ImportError,
        KeyError,
        TypeError,
        ValueError,
        RuntimeError,
        OSError,
        cv2.error,
    ) as exc:
        cli.exit(1, f"Inspection failed: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
