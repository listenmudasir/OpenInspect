"""Portable OpenInspect runner. Only NumPy, OpenCV and the standard library.

MIT License

Copyright (c) 2026 Mudasir Hussain Bhat

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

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
    "classical": "Supervised spatial texture",
}
CLASSICAL_LEVELS = (8,)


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


def _channel_quantile(values, q):
    rows = values.reshape(-1, values.shape[-1])
    position = (len(rows) - 1) * q
    low, high = int(np.floor(position)), int(np.ceil(position))
    selected = np.partition(rows, (low, high), axis=0)
    if low == high:
        return selected[low]
    fraction = position - low
    return selected[low] * (1 - fraction) + selected[high] * fraction


def _classical_features_and_evidence(im, model=None):
    """Build the spatial-pyramid vector and, for inference, a coarse cue map."""
    patches = grid(im).reshape(19, 19, -1)
    features = []
    evidence = (
        np.zeros((CLASSICAL_LEVELS[-1], CLASSICAL_LEVELS[-1]), dtype=np.float64)
        if model is not None
        else None
    )
    center = model["classical_center"] if model is not None else None
    scale = model["classical_scale"] if model is not None else None
    weights = model["classical_weights"] if model is not None else None
    offset = 0

    def contribution(values, index):
        count = len(values)
        result = (
            (values - center[index : index + count])
            / scale[index : index + count]
            * weights[index : index + count]
        )
        return result

    for level in CLASSICAL_LEVELS:
        ys = np.linspace(0, 19, level + 1, dtype=int)
        xs = np.linspace(0, 19, level + 1, dtype=int)
        for iy in range(level):
            for ix in range(level):
                y0, y1 = ys[iy], ys[iy + 1]
                x0, x1 = xs[ix], xs[ix + 1]
                cell = patches[y0:y1, x0:x1]
                mean = cell.mean((0, 1))
                features.append(mean)
                if level == 8 and model is not None:
                    evidence[iy, ix] += contribution(mean, offset).sum()
                offset += len(mean)

                upper = _channel_quantile(cell, 0.9)
                features.append(upper)
                if level == 8 and model is not None:
                    evidence[iy, ix] += contribution(upper, offset).sum()
                offset += len(upper)

    for quantile in (0.5, 0.9, 0.99, 1.0):
        values = _channel_quantile(patches, quantile)
        features.append(values)
        offset += len(values)

    vector = np.concatenate(features).astype(np.float64)
    if model is None:
        return vector, None, None
    score = float(
        ((vector - center) / scale) @ weights + model["classical_bias"]
    )
    evidence += (score - evidence.sum()) / evidence.size
    return vector, evidence, score


def classical_features(im):
    """Spatial-pyramid summaries of local intensity, edge and texture features."""
    return _classical_features_and_evidence(im)[0]


def classical_response(im, model):
    _, evidence, score = _classical_features_and_evidence(im, model)
    heat = cv2.resize(evidence.astype(np.float32), im.shape[::-1])
    return score, heat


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


def load_encoder(model):
    try:
        import onnxruntime as ort
    except ImportError as exc:
        raise ValueError("Install onnxruntime to run the learned encoder") from exc
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.inter_op_num_threads = 1
    try:
        session = ort.InferenceSession(
            model["encoder"].tobytes(),
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )
    except Exception as exc:
        raise ValueError(f"Cannot initialize ONNX encoder: {exc}") from exc
    inputs, outputs = session.get_inputs(), session.get_outputs()
    if (
        len(inputs) != 1
        or inputs[0].name != "gray"
        or inputs[0].shape != [1, 1, 160, 160]
        or len(outputs) != 1
        or outputs[0].shape != [1, 384, 20, 20]
    ):
        raise ValueError("Expected the OpenInspect 160px patch encoder")
    model["session"] = session
    return ort.__version__


def patch_features(im, model):
    x = cv2.resize(im, (160, 160), interpolation=cv2.INTER_AREA).astype(np.float32)
    try:
        features = model["session"].run(None, {"gray": x[None, None]})[0]
    except Exception as exc:
        raise ValueError(f"Encoder inference failed: {exc}") from exc
    if (
        features.shape != (1, 384, 20, 20)
        or features.dtype != np.float32
        or not np.isfinite(features).all()
    ):
        raise ValueError("Invalid ONNX feature map")
    return np.ascontiguousarray(features[0].reshape(384, -1).T)


def nearest_distances(patches, bank):
    # Squared query norms are constant across candidates. Recompute the selected
    # distance directly to avoid cancellation near an exact match.
    costs = (bank * bank).sum(axis=1) - 2 * (patches @ bank.T)
    return np.linalg.norm(patches - bank[costs.argmin(axis=1)], axis=1)


def response(method, im, ref, model, binary_cutoff):
    if method == "patchcore":
        patches = patch_features(im, model)
        distances = nearest_distances(patches, model["deep_bank"])
        return cv2.resize(distances.reshape(20, 20), im.shape[::-1])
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


def check_exposure(im):
    if im.size == 0 or np.ptp(im) < 3:
        raise ValueError("Flat or empty frame")
    # Permit isolated hot/dead pixels without treating them as evidence of exposure.
    if np.count_nonzero(im > 8) <= im.size * 0.001:
        raise ValueError("Dark frame")
    if np.count_nonzero(im < 247) <= im.size * 0.001:
        raise ValueError("Saturated frame")


def register(image, config, model):
    """Locate fixed fixture marks. Offsets map reference pixels to capture pixels."""
    settings = config.get("registration")
    if settings is None:
        if "mark_0" in model:
            raise ValueError("Registration settings missing")
        im = crop(image, config)
        check_exposure(im)
        return im, {}
    check_exposure(image)
    radius = settings["max_shift"]
    if any(abs(a - b) > radius for a, b in zip(image.shape, config["shape"])):
        raise ValueError("Registration frame dimensions outside tolerance")
    offsets, scores = [], []
    for i, (x, y, w, h) in enumerate(settings["marks"]):
        template = model[f"mark_{i}"]
        left, top = max(0, x - radius - 1), max(0, y - radius - 1)
        window = image[top : y + h + radius + 1, left : x + w + radius + 1]
        if (
            window.shape[0] < h
            or window.shape[1] < w
            or template.shape != (h, w)
            or template.std() < 5
        ):
            raise ValueError(f"Registration mark {i} missing or low contrast")

        # Reduce interpolation sensitivity. Exclude filter borders on both sides
        # so identical marks at different positions retain identical scores.
        def smooth(a):
            return cv2.GaussianBlur(a, (5, 5), 1)[2:-2, 2:-2]

        target = smooth(template)
        if np.ptp(target) < 3:
            raise ValueError(f"Registration mark {i} lacks usable texture")
        matches = cv2.matchTemplate(smooth(window), target, cv2.TM_CCOEFF_NORMED)
        _, quality, _, (u, v) = cv2.minMaxLoc(matches)
        dx, dy = left + u - x, top + v - y
        if not np.isfinite(matches).all() or quality < settings["min_quality"]:
            raise ValueError(f"Registration mark {i} weak correlation {quality:.4f}")
        if max(abs(dx), abs(dy)) > radius:
            raise ValueError("Registration shift outside tolerance")
        matches[max(0, v - 3) : v + 4, max(0, u - 3) : u + 4] = -1
        if matches.max() >= quality - 0.05:
            raise ValueError(f"Registration mark {i} ambiguous")
        offsets.append((dx, dy))
        scores.append(quality)
    # Least-squares 2D rigid fit. Never scale the part to hide a size change.
    if len(offsets) < 2:
        raise ValueError("Registration needs at least two marks")
    src = np.array(
        [[x + (w - 1) / 2, y + (h - 1) / 2] for x, y, w, h in settings["marks"]]
    )
    dst = src + offsets
    a, b = src - src.mean(0), dst - dst.mean(0)
    angle = np.arctan2(np.sum(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]), np.sum(a * b))
    c, s = np.cos(angle), np.sin(angle)
    rotation = np.array([[c, -s], [s, c]])
    shift = dst.mean(0) - rotation @ src.mean(0)
    residual = np.linalg.norm(src @ rotation.T + shift - dst, axis=1).max()
    if abs(np.degrees(angle)) > 1 or residual > 1:
        raise ValueError("Registration marks disagree or exceed rotation limit")
    x, y, w, h = config["roi"]
    corners = np.array([[x, y], [x + w - 1, y], [x, y + h - 1], [x + w - 1, y + h - 1]])
    mapped = corners @ rotation.T + shift
    if np.any(mapped < 0) or np.any(mapped > np.array(image.shape[::-1]) - 1):
        raise ValueError("Registration would clip inspection region")
    matrix = np.column_stack((rotation, rotation @ [x, y] + shift))
    im = cv2.warpAffine(
        image, matrix, (w, h), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
    )
    check_exposure(im)
    return im, dict(
        alignment_quality=min(scores),
        shift_xy=shift.tolist(),
        rotation_deg=float(np.degrees(angle)),
        residual_px=float(residual),
    )


def evaluate(method, image, template, config, model, details=None):
    im, alignment = register(image, config, model)
    if details is not None:
        details.update(alignment)
    if config["paired"]:
        if template is None:
            raise ValueError("Missing reference")
        ref = crop(template, config)
        check_exposure(ref)
    else:
        ref = model["reference"]
    if method == "classical":
        value, heat = classical_response(im, model)
    else:
        heat = response(method, im, ref, model, config.get("binary_cutoff", 127))
        if not np.isfinite(heat).all():
            raise ValueError("Non-finite detector output")
        _, value, _, _ = cv2.minMaxLoc(heat)
    if not np.isfinite(heat).all():
        raise ValueError("Non-finite detector output")
    _, _, _, (x, y) = cv2.minMaxLoc(heat)
    ox, oy, _, _ = config["roi"]
    return float(value), [x + ox, y + oy], heat


def decide(value, threshold):
    return "REVIEW" if value > threshold else "CLEAR"


def infer(path, refdir, recipe, model, overlays=None, timeout_ms=None):
    start = time.perf_counter()
    image = read(path)
    template = read(refdir / path.name) if recipe["paired"] else None
    if template is not None and np.array_equal(image, template):
        raise ValueError(
            "Capture is identical to its paired reference. Check file routing."
        )
    details = {}
    score, peak, _ = evaluate(recipe["method"], image, template, recipe, model, details)
    if "shift_xy" in details:
        angle = np.radians(details["rotation_deg"])
        c, s = np.cos(angle), np.sin(angle)
        details["capture_peak_xy"] = (
            np.rint(np.array([[c, -s], [s, c]]) @ peak + details["shift_xy"])
            .astype(int)
            .tolist()
        )
    verdict = decide(score, recipe["threshold"])
    ms = round((time.perf_counter() - start) * 1000, 3)
    if overlays and verdict == "REVIEW":
        overlays.mkdir(parents=True, exist_ok=True)
        view = cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
        cv2.drawMarker(
            view,
            tuple(details.get("capture_peak_xy", peak)),
            (0, 130, 255),
            cv2.MARKER_CROSS,
            28,
            2,
        )
        if not cv2.imwrite(str(overlays / (path.name + ".png")), view):
            raise OSError("Could not save evidence")
    if timeout_ms is not None and (time.perf_counter() - start) * 1000 >= timeout_ms:
        raise TimeoutError("Inspection timeout")
    return dict(
        **details,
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
    parser.add_argument(
        "--timeout-ms", type=float, help="Discard late per-image results"
    )
    args = parser.parse_args()
    if args.timeout_ms is not None and not 0 < args.timeout_ms < float("inf"):
        parser.error("--timeout-ms must be finite and positive")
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
        if recipe["method"] == "patchcore":
            load_encoder(model)
        if recipe["paired"] != bool(args.references):
            raise ValueError("Supply --references exactly when paired is true")
        paths = (
            [args.input]
            if not args.input.is_dir()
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
                row.update(
                    infer(
                        path,
                        args.references,
                        recipe,
                        model,
                        args.overlays,
                        args.timeout_ms,
                    )
                )
                if row["decision"] == "REVIEW" and code == 0:
                    code = 2
            except (ValueError, OSError, KeyError, cv2.error) as err:
                row.update(decision="ERROR", error=str(err))
                code = 1
            print(json.dumps(row, allow_nan=False), flush=True)
        return code
    except (KeyError, ValueError, OSError, cv2.error) as err:
        print(f"Inspection stopped: {err}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
