"""Portable OpenInspect runner. Only NumPy, OpenCV and the standard library."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
import time

import cv2
import numpy as np

FORMATS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}
NAMES = {
    "tolerance": "Edge tolerance",
    "binary": "Binary core",
    "blur": "Smoothed difference",
    "adaptive": "Variation map",
    "memory": "Patch memory",
    "spot": "Dark spot",
}


def read(path):
    raw = np.fromfile(path, dtype=np.uint8)
    im = cv2.imdecode(raw, cv2.IMREAD_UNCHANGED) if raw.size else None
    if im is None or im.dtype != np.uint8:
        raise ValueError(f"Expected a readable 8-bit image: {path.name}")
    if im.ndim == 3:
        im = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    return im


def crop(im, config):
    if list(im.shape) != config["shape"]:
        raise ValueError(f"Expected H×W {config['shape']}, got {list(im.shape)}")
    x, y, w, h = config["roi"]
    return np.ascontiguousarray(im[y : y + h, x : x + w])


def grid(im):
    """Position-independent patch features at a fixed descriptor resolution."""
    a = cv2.resize(im, (160, 160), interpolation=cv2.INTER_AREA).astype(np.float32)

    def mean(z):
        return cv2.blur(z, (16, 16))[8::8, 8::8]

    def peak(z):
        return cv2.dilate(z, np.ones((16, 16), np.uint8))[8::8, 8::8]

    mu = mean(a)
    cols = [mu, np.sqrt(np.maximum(mean(a * a) - mu * mu, 0))]
    for dx in (0, 1):
        g = np.abs(cv2.Sobel(a, cv2.CV_32F, dx, 1 - dx))
        cols.extend((mean(g), peak(g)))
    for n in (5, 15):
        diff = a - cv2.blur(a, (n, n))
        cols.extend((peak(diff), peak(-diff), mean(np.abs(diff))))
    return np.stack(cols, axis=2).reshape(-1, len(cols))


def spot_map(im):
    a = cv2.GaussianBlur(im.astype(np.float32), (5, 5), 1)
    response = np.zeros_like(a)
    for r in (4, 8, 12, 18, 25):
        if min(im.shape) <= 2 * r:
            continue
        smooth = cv2.GaussianBlur(a, (0, 0), r * 0.14)
        rim = []
        for i in range(8):
            dx = round(r * np.cos(i * np.pi / 4))
            dy = round(r * np.sin(i * np.pi / 4))
            rim.append(
                smooth[r + dy : im.shape[0] - r + dy, r + dx : im.shape[1] - r + dx]
            )
        region = response[r:-r, r:-r]
        np.maximum(region, np.minimum.reduce(rim) - smooth[r:-r, r:-r], out=region)
    return response


def response(method, im, ref, model, binary_cutoff):
    if method == "spot":
        return spot_map(im)
    if method == "memory":
        features = (grid(im) - model["center"]) / model["scale"]
        d, _ = cv2.batchDistance(
            features, model["bank"], cv2.CV_32F, normType=cv2.NORM_L2, K=3
        )
        return cv2.resize(d.mean(1).reshape(19, 19), im.shape[::-1])
    if method == "binary":
        mask = ((im > binary_cutoff) != (ref > binary_cutoff)).astype(np.uint8)
        return cv2.distanceTransform(mask, cv2.DIST_L2, 5)
    if method == "tolerance":
        # Permit displacement of edges by up to three pixels, in either direction.
        kernel = np.ones((7, 7), np.uint8)
        pos = cv2.subtract(im, cv2.dilate(ref, kernel))
        neg = cv2.subtract(cv2.erode(ref, kernel), im)
        return cv2.blur(
            np.maximum(pos, neg).astype(np.float32),
            (5, 5),
            borderType=cv2.BORDER_CONSTANT,
        )
    if method == "adaptive":
        residual = im.astype(np.float32) - ref.astype(np.float32)
        return cv2.blur(np.abs(residual - model["bias"]) / model["spread"], (7, 7))
    if method == "blur":
        return cv2.GaussianBlur(cv2.absdiff(im, ref).astype(np.float32), (9, 9), 2)
    raise ValueError("Unknown method")


def evaluate(method, image, template, config, model):
    im = crop(image, config)
    if int(im.max()) - int(im.min()) < 3:
        raise ValueError("Flat capture. Check illumination and input.")
    if config["paired"]:
        if template is None:
            raise ValueError("Missing reference")
        ref = crop(template, config)
        if np.ptp(ref) < 3:
            raise ValueError("Flat reference")
    else:
        ref = model["reference"]
    heat = response(method, im, ref, model, config.get("binary_cutoff", 127))
    if not np.isfinite(heat).all():
        raise ValueError("Non-finite detector output")
    _, value, _, (x, y) = cv2.minMaxLoc(heat)
    ox, oy, _, _ = config["roi"]
    return value, [x + ox, y + oy], heat


def decide(value, threshold):
    return "REVIEW" if value > threshold else "CLEAR"


def infer(path, refdir, recipe, model, overlays=None):
    start = time.perf_counter()
    image = read(path)
    template = read(refdir / path.name) if recipe["paired"] else None
    if template is not None and np.array_equal(image, template):
        raise ValueError(
            "Capture is identical to its paired reference. Check file routing."
        )
    score, peak, _ = evaluate(recipe["method"], image, template, recipe, model)
    verdict = decide(score, recipe["threshold"])
    ms = round((time.perf_counter() - start) * 1000, 3)
    if overlays and verdict == "REVIEW":
        overlays.mkdir(parents=True, exist_ok=True)
        view = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        cv2.drawMarker(view, tuple(peak), (0, 130, 255), cv2.MARKER_CROSS, 28, 2)
        if not cv2.imwrite(str(overlays / (path.name + ".png")), view):
            raise OSError("Could not save evidence")
    return dict(
        decision=verdict,
        score=score,
        peak_xy=peak,
        threshold=recipe["threshold"],
        read_and_score_ms=ms,
    )


def main():
    parser = argparse.ArgumentParser(description="Run an exported OpenInspect recipe")
    parser.add_argument("input", type=Path, help="One image or a flat folder")
    parser.add_argument(
        "--references", type=Path, help="Same filenames, paired recipes only"
    )
    parser.add_argument(
        "--overlays", type=Path, help="Write review markers to this directory"
    )
    args = parser.parse_args()
    cv2.setNumThreads(1)
    folder = Path(__file__).resolve().parent
    try:
        metadata = (folder / "recipe.json").read_bytes()
        recipe = json.loads(metadata)
        if recipe["status"] != "QUALIFIED":
            raise ValueError("Unqualified recipe")
        weights = folder / "parameters.npz"
        if sha256(weights.read_bytes()).hexdigest() != recipe["sha256"]:
            raise ValueError("Parameter checksum mismatch")
        with np.load(weights, allow_pickle=False) as params:
            model = dict(params)
        if recipe["paired"] != bool(args.references):
            raise ValueError("Supply --references exactly when paired is true")
        paths = (
            [args.input]
            if args.input.is_file()
            else sorted(
                p
                for p in args.input.iterdir()
                if p.is_file() and p.suffix.lower() in FORMATS
            )
        )
        if not paths:
            raise ValueError("No supported images found")
        code = 0
        for path in paths:
            row = dict(image=path.name, recipe_id=sha256(metadata).hexdigest()[:16])
            try:
                row.update(infer(path, args.references, recipe, model, args.overlays))
                if row["decision"] == "REVIEW" and code == 0:
                    code = 2
            except (ValueError, OSError, cv2.error) as err:
                row.update(decision="ERROR", error=str(err))
                code = 1
            print(json.dumps(row, allow_nan=False), flush=True)
        return code
    except (KeyError, ValueError, OSError, cv2.error) as err:
        print(f"Inspection stopped: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
