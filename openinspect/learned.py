"""Build a bounded memory of normal patch embeddings using fit captures only."""

import numpy as np

from .runtime import patch_features, register


def coreset(features, size=512):
    """Greedy farthest-first selection in a seeded random projection."""
    rng = np.random.default_rng(512)
    projection = rng.standard_normal((features.shape[1], 32), dtype=np.float32)
    # Fixed reduction order avoids dependence on the number of BLAS threads.
    z = np.einsum("ij,jk->ik", features, projection)
    nearest = np.full(len(z), np.inf, dtype=np.float32)
    chosen = []
    idx = 0
    for _ in range(min(size, len(z))):
        chosen.append(idx)
        diff = z - z[idx]
        np.minimum(nearest, np.einsum("ij,ij->i", diff, diff), out=nearest)
        idx = int(nearest.argmax())
        if nearest[idx] <= 0:
            break
    return features[chosen].copy()


def fit_bank(items, config, model):
    # Uniform bounded reservoir via independent random priorities.
    rng = np.random.default_rng(512)
    priorities = np.empty(0)
    reservoir = np.empty((0, 384), np.float32)
    for item in items:
        if item.label != "good":
            raise ValueError("Patch memory requires good fit captures")
        image, _ = register(item.load()[0], config, model)
        patches = patch_features(image, model)
        priorities = np.concatenate((priorities, rng.random(len(patches))))
        reservoir = np.vstack((reservoir, patches))
        if len(priorities) > 16384:
            keep = np.argpartition(priorities, 16384)[:16384]
            priorities, reservoir = priorities[keep], reservoir[keep]
    return coreset(reservoir)
