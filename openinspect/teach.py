"""Good-only inspection of repeatable views. All maps use reference coordinates."""

import math
from hashlib import sha256
import cv2
import numpy as np

from .runtime import check_exposure

VERSION = "teach-1"


def decode(raw):
    im = (
        cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
        if raw
        else None
    )
    if (
        im is None
        or im.dtype != np.uint8
        or im.ndim not in (2, 3)
        or (im.ndim == 3 and im.shape[2] != 3)
    ):
        raise ValueError("Expected an 8-bit grayscale or color image")
    if min(im.shape[:2]) < 96 or max(im.shape[:2]) > 8192:
        raise ValueError("Use images between 96 and 8192 pixels per side")
    if im.ndim == 2:
        im = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
    check_exposure(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY))
    return im


def fingerprint(im):
    return sha256(str(im.shape).encode() + im.tobytes()).hexdigest()


def resize(im):
    h, w = im.shape[:2]
    s = min(1, 640 / max(h, w))
    return cv2.resize(im, (round(s * w), round(s * h)), interpolation=cv2.INTER_AREA)


def small(im):
    gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
    return cv2.resize(gray, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)


def align(reference, im):
    """Find the better of two orientations and refine a rigid displacement."""
    a, b = small(reference), small(im)
    h, w = a.shape
    x, y = int(w * 0.13), int(h * 0.13)
    target = a[y : h - y, x : w - x]
    options = []
    for flip, src in enumerate((b, cv2.flip(b, -1))):
        _, corr, _, (u, v) = cv2.minMaxLoc(
            cv2.matchTemplate(src, target, cv2.TM_CCOEFF_NORMED)
        )
        options.append((corr, flip, u - x, v - y))
    best, other = sorted(options, reverse=True)
    corr, flipped, dx, dy = best
    if corr < 0.40 or corr - other[0] < 0.025:
        raise ValueError(
            f"Ambiguous pose (match {corr:.3f}, gap {corr - other[0]:.3f})"
        )
    if flipped:
        im, b = cv2.flip(im, -1), cv2.flip(b, -1)
    initial = np.float32([[1, 0, dx], [0, 1, dy]])
    translation = initial.copy()
    try:
        _, matrix = cv2.findTransformECC(
            a,
            b,
            initial,
            cv2.MOTION_EUCLIDEAN,
            (cv2.TERM_CRITERIA_COUNT | cv2.TERM_CRITERIA_EPS, 20, 0.0001),
            None,
            5,
        )
    except cv2.error as exc:
        raise ValueError("Registration did not converge") from exc
    matrix[:, 2] *= 2
    H, W = im.shape[:2]
    if not np.isfinite(matrix).all() or abs(matrix[0, 1]) > 0.09 or matrix[0, 0] < 0:
        raise ValueError("Rotation outside supported range")

    def warp(transform):
        aligned = cv2.warpAffine(
            im, transform, (W, H), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP
        )
        quality = cv2.computeECC(target, small(aligned)[y : h - y, x : w - x])
        return aligned, quality

    # Preserve subpixel alignment. Only attempt integer recovery after failed ECC quality.
    aligned, quality = warp(matrix)
    if quality < 0.65 and corr >= 0.65:
        translation[:, 2] *= 2
        coarse, coarse_quality = warp(translation)
        if coarse_quality > quality:
            matrix, aligned, quality = translation, coarse, coarse_quality
    valid = cv2.warpAffine(
        np.full((H, W), 255, np.uint8),
        matrix,
        (W, H),
        flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
    )
    if not math.isfinite(quality) or quality < 0.65:
        raise ValueError(f"Poor alignment ({quality:.3f})")
    if flipped:
        matrix = -matrix
        matrix[:, 2] += [W - 1, H - 1]
    return aligned, valid, matrix, quality


def features(im):
    # Lightness, opponent colors and local texture at three spatial scales.
    lab = cv2.cvtColor(im, cv2.COLOR_BGR2LAB).astype(np.float32)
    luminance = lab[:, :, 0]
    band = cv2.absdiff(luminance, cv2.GaussianBlur(luminance, (0, 0), 2))
    return np.dstack([lab, band * 2])


def describe(x, side):
    return cv2.boxFilter(x, -1, (side, side))


def fit(images, roi=None):
    if not 3 <= len(images) <= 64:
        raise ValueError("Teach with 3 to 64 verified good parts")
    shape = images[0].shape
    reference = resize(images[0])
    h, w = reference.shape[:2]
    x, y, r, b = roi if roi is not None else (0.12, 0.15, 0.88, 0.85)
    if not (
        0 <= x < r <= 1 and 0 <= y < b <= 1 and (r - x) * w >= 24 and (b - y) * h >= 24
    ):
        raise ValueError("Invalid inspection rectangle")
    rect = tuple(map(round, (x * w, y * h, r * w, b * h)))
    result = dict(shape=shape, reference=reference, rect=rect, seen=set(), stats=[])
    sums = {}
    for im in images:
        image, _, _ = prepare(result, im)
        result["seen"].add(fingerprint(im))
        f = features(image)
        for side in (3, 9, 21):
            sample = describe(f, side)
            if side not in sums:
                sums[side] = [sample.astype(float), np.zeros_like(sample, dtype=float)]
            mean, m2 = sums[side]
            delta = sample - mean
            mean += delta / len(result["seen"])
            m2 += delta * (sample - mean)
    for side, (mean, m2) in sums.items():
        std = np.sqrt(m2 / (len(images) - 1) + np.array([10.0, 4.0, 4.0, 5.0]) ** 2)
        result["stats"].append((side, mean.astype(np.float32), std.astype(np.float32)))
    return result


def prepare(model, im):
    if im.shape != model["shape"]:
        raise ValueError("Image dimensions changed")
    if fingerprint(im) in model["seen"]:
        raise ValueError("Duplicate teaching or calibration capture")
    image, valid, matrix, quality = align(model["reference"], resize(im))
    x, y, r, b = model["rect"]
    margin = 10
    if (
        x < margin
        or y < margin
        or r > image.shape[1] - margin
        or b > image.shape[0] - margin
        or valid[y - margin : b + margin, x - margin : r + margin].min() < 255
    ):
        raise ValueError("Inspection area lacks coverage after alignment")
    return image, matrix, quality


def maps(model, image):
    f = features(image)
    x, y, r, b = model["rect"]
    heat = np.zeros(image.shape[:2], np.float32)
    for side, mean, std in model["stats"]:
        delta = describe(f, side) - mean
        z = delta / std
        if side == 9:
            absolute = np.abs(delta[:, :, 0])
            variation = np.abs(z[:, :, 0])
        power = np.einsum("ijk,ijk->ij", z, z)
        heat += cv2.blur(power, (7, 7))
    return {
        k: v[y:b, x:r]
        for k, v in dict(
            difference=absolute, variation=variation, multiscale=np.sqrt(heat / 3)
        ).items()
    }


def measure(model, im):
    aligned, matrix, quality = prepare(model, im)
    responses = maps(model, aligned)
    return (
        {name: float(values.max()) for name, values in responses.items()},
        responses,
        aligned,
        matrix,
        quality,
    )


METHODS = ("difference", "variation", "multiscale")


def cutoff(values, alpha):
    if not 0.001 <= alpha <= 0.25 or not all(math.isfinite(x) for x in values):
        raise ValueError("Invalid rate or score")
    rank = math.ceil((len(values) + 1) * (1 - alpha))
    if rank > len(values):
        raise ValueError(
            f"Need at least {math.ceil(1 / alpha) - 1} separate good calibration images"
        )
    return sorted(values)[rank - 1]


def calibrate(model, images, alpha=0.05):
    if "thresholds" in model:
        raise ValueError("Already calibrated")
    rows = []
    temp = {**model, "seen": model["seen"].copy()}
    for im in images:
        scores, *_ = measure(temp, im)
        temp["seen"].add(fingerprint(im))
        rows.append(scores)
    thresholds = {name: cutoff([r[name] for r in rows], alpha) for name in METHODS}
    model.update(
        seen=temp["seen"], thresholds=thresholds, calibration=rows, alpha=alpha
    )
    return model


def evaluate(model, im):
    scores, responses, image, matrix, quality = measure(model, im)
    x, y, r, b = model["rect"]
    answer = {}
    for name, score in scores.items():
        threshold = model["thresholds"][name]
        u, v = cv2.minMaxLoc(responses[name])[3]
        point = matrix @ np.array([x + u, y + v, 1.0])
        scale = np.array(im.shape[1::-1]) / np.array(image.shape[1::-1])
        loc = np.rint((point + 0.5) * scale - 0.5).astype(int)
        answer[name] = dict(
            score=score,
            threshold=threshold,
            status="REVIEW" if score > threshold else "NO_SIGNAL",
            peak=[x + u, y + v],
            capture_peak=loc.tolist(),
        )
    return answer, image, responses, quality, matrix


def overlay(model, image, responses, answer, method="multiscale"):
    view = image.copy()
    x, y, r, b = model["rect"]
    row = answer[method]
    roi = view[y:b, x:r]
    selected = responses[method] > np.float64(row["threshold"])
    roi[selected] = np.uint8(roi[selected] * 0.34 + np.array([40, 100, 255]) * 0.66)
    cv2.rectangle(view, (x, y), (r - 1, b - 1), (228, 221, 41), 1)
    if row["status"] == "REVIEW":
        cv2.drawMarker(
            view, tuple(row["peak"]), (20, 247, 255), cv2.MARKER_CROSS, 19, 2
        )
    return view
