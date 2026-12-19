"""Group review crops without a class vocabulary or labels."""

import cv2
import numpy as np


def descriptor(image, peak, heat):
    """Normalized, low-frequency appearance at two scales around the strongest response."""
    x, y = peak
    if not (0 <= x < image.shape[1] and 0 <= y < image.shape[0]):
        raise ValueError("Peak outside capture")
    # The peak can wander along a ridge. Center on its connected response.
    _, labels, _, centers = cv2.connectedComponentsWithStats(
        (heat >= 0.6 * heat[y, x]).astype(np.uint8)
    )
    x, y = centers[labels[y, x]]
    parts = []
    for side in (32, 80):
        patch = cv2.getRectSubPix(image, (side, side), (float(x), float(y)))
        cells = cv2.resize(patch, (8, 8), interpolation=cv2.INTER_AREA).astype(
            np.float32
        )
        cells -= cells.mean()
        parts.append(cells.ravel() / max(float(np.linalg.norm(cells)), 1.0))
    response = cv2.getRectSubPix(heat, (80, 80), (float(x), float(y)))
    cells = cv2.resize(response, (10, 10), interpolation=cv2.INTER_AREA).ravel()
    parts.append(1.5 * cells / max(float(np.linalg.norm(cells)), 1e-6))
    vector = np.concatenate(parts)
    return vector / max(float(np.linalg.norm(vector)), 1e-6)


def closest(vector, prototypes, cutoff):
    if not prototypes:
        return None, None
    similarity = np.einsum("ij,j->i", np.asarray(prototypes), vector)
    best = int(similarity.argmax())
    value = float(np.clip(similarity[best], -1, 1))
    return (best if value >= cutoff else None), value
