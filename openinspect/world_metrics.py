"""Operating point and spatial ranking metrics at the common 128 x 128 grid."""

from io import BytesIO
import json
import math
from math import exp, fsum, lgamma, log, log1p
import cv2
import numpy as np

from .foundation import SIZE
from .teach import cutoff
from .world import save, summary
from .world_data import mask_data, digest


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
    return exp(peak) * fsum(exp(term - peak) for term in terms)


def _validate_counts(successes, trials, confidence):
    if type(successes) is not int or type(trials) is not int:
        raise ValueError("Successes and trials must be integers")
    if trials < 1 or not 0 <= successes <= trials:
        raise ValueError("Require 0 <= successes <= trials and trials >= 1")
    if not 0 < confidence < 1:
        raise ValueError("Confidence must be a fraction in (0, 1)")


def clopper_pearson_lower(successes, trials, confidence=0.95):
    """One-sided exact binomial lower confidence bound."""
    _validate_counts(successes, trials, confidence)
    if successes == 0:
        return 0.0
    alpha = 1 - confidence
    low, high = 0.0, 1.0
    for _ in range(64):
        middle = (low + high) / 2
        tail = _binomial_cdf(trials - successes, trials, 1 - middle)
        if tail < alpha:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def clopper_pearson_upper(successes, trials, confidence=0.95):
    """One-sided exact binomial upper confidence bound."""
    _validate_counts(successes, trials, confidence)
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


def auroc(rows):
    """ROC AUC using average ranks for ties."""
    positives = sum(row["truth"] == "defect" for row in rows)
    negatives = len(rows) - positives
    if not positives or not negatives:
        raise ValueError("AUROC requires both classes")
    ordered = sorted(rows, key=lambda row: row["score"])
    positive_rank_sum = 0.0
    index = 0
    while index < len(ordered):
        end = index + 1
        while (
            end < len(ordered)
            and ordered[end]["score"] == ordered[index]["score"]
        ):
            end += 1
        average_rank = ((index + 1) + end) / 2
        positive_rank_sum += average_rank * sum(
            row["truth"] == "defect" for row in ordered[index:end]
        )
        index = end
    return (
        positive_rank_sum - positives * (positives + 1) / 2
    ) / (positives * negatives)


def aupro(fields, labels, limit=0.30):
    """Region-weighted ROC. Include good backgrounds, group ties, clip at limit."""
    weights = []
    regions = 0
    for mask in labels:
        n, components = cv2.connectedComponents(mask.astype(np.uint8), connectivity=8)
        regions += n - 1
        counts = np.bincount(components.ravel())
        w = 1.0 / np.maximum(counts, 1)
        w[0] = 0
        weights.append(w[components])
    if not regions:
        return None
    flat = np.asarray(fields).ravel()
    order = np.argsort(-flat, kind="stable")
    fg = np.asarray(weights).ravel()[order]
    bg = fg == 0
    if not bg.any():
        return None
    ends = np.flatnonzero(np.r_[np.diff(flat[order]) != 0, True])
    x = np.r_[0.0, np.cumsum(bg)[ends] / bg.sum()]
    y = np.r_[0.0, np.cumsum(fg)[ends] / regions]
    end = int(np.searchsorted(x, limit, side="right"))
    xs = np.r_[x[:end], limit]
    ys = np.r_[y[:end], np.interp(limit, x, y)]
    return float(np.sum(np.diff(xs) * (ys[:-1] + ys[1:]) * 0.5) / limit)


def metrics(records, method, threshold):
    predicted = [r["methods"][method] for r in records]
    labels = [r["truth"] == "defect" for r in records]
    flags = [r["score"] > threshold for r in predicted]
    tp = sum(f and d for f, d in zip(flags, labels))
    fp = sum(f and not d for f, d in zip(flags, labels))
    defects, good = sum(labels), len(labels) - sum(labels)
    if not good or not defects:
        raise ValueError("Need both classes")
    ious = [r["intersection"] / r["union"] for r in predicted if "union" in r]
    families = {}
    for rec, flag in zip(records, flags):
        if rec["truth"] == "defect":
            stat = families.setdefault(
                rec.get("family", "unspecified"), dict(flagged=0, total=0)
            )
            stat["total"] += 1
            stat["flagged"] += int(flag)
    result = dict(
        tp=tp,
        fp=fp,
        defects=defects,
        good=good,
        recall=tp / defects,
        escape=(defects - tp) / defects,
        false_call=fp / good,
        precision=tp / (tp + fp) if tp + fp else None,
        f1=2 * tp / (tp + fp + defects),
        recall_lower=clopper_pearson_lower(tp, defects),
        false_upper=clopper_pearson_upper(fp, good),
        auroc=auroc(
            [
                dict(score=r["score"], truth=obs["truth"])
                for r, obs in zip(predicted, records)
            ]
        ),
        masks=len(ious),
        miou=sum(ious) / len(ious) if ious else None,
        families=families,
    )
    for key in ("mask", "box"):
        hits = [
            flag and row[key + "_hit"]
            for flag, row in zip(flags, predicted)
            if key + "_hit" in row
        ]
        result[key + "_hits"] = sum(hits)
        result[key + "_count"] = len(hits)
    return result


def operating_points(lock, records):
    cal = lock["calibration"]
    roster = lock["roster"]
    if len({r["sha256"] for r in roster}) != len(roster) or len(
        {r["image"] for r in roster}
    ) != len(roster):
        raise ValueError("Repeated input in archived roster")
    groups = {}
    for item in roster:
        if groups.setdefault(item["group"], item["role"]) != item["role"]:
            raise ValueError("Overlapping group")
    if [r["image"] for r in cal] != [
        r["image"] for r in roster if r["role"] == "calibration"
    ]:
        raise ValueError("Wrong calibration roster")
    if [(r["image"], r["truth"]) for r in records] != [
        (r["image"], r["truth"]) for r in roster if r["role"] == "test"
    ]:
        raise ValueError("Wrong test roster")
    result = {}
    for method, value in lock["thresholds"].items():
        if value != cutoff([r["scores"][method] for r in cal], lock["alpha"]):
            raise ValueError("Threshold is inconsistent with calibration")
        for r in records:
            pred = r["methods"][method]
            if (
                not math.isfinite(pred["score"])
                or (pred["score"] > value) != pred["flagged"]
            ):
                raise ValueError("Wrong test prediction")
        result[method] = metrics(records, method, value)
    return result


def evaluate(folder, masks):
    lock = (folder / "lock.json").read_bytes()
    cfg = json.loads(lock)
    raw = json.loads((folder / "raw.json").read_bytes())
    tests = [r for r in cfg["roster"] if r["role"] == "test"]
    if digest(lock) != raw["lock"] or len(raw["records"]) != len(tests):
        raise ValueError("Study changed")
    records = []
    fields = {key: [] for key in cfg["thresholds"]}
    labels = []
    for i, (row, record) in enumerate(zip(tests, raw["records"])):
        blob = (folder / "maps" / f"{i:04}.npz").read_bytes()
        if record["image"] != row["image"] or digest(blob) != record["maps_sha256"]:
            raise ValueError("Roster or map mismatch")
        mask = None
        if row["truth"] == "good":
            mask = np.zeros((SIZE, SIZE), bool)
        elif row.get("mask"):
            gt, _ = mask_data(row, masks)
            if gt.any():
                mask = (
                    cv2.resize(
                        gt.astype(np.float32),
                        (SIZE, SIZE),
                        interpolation=cv2.INTER_AREA,
                    )
                    > 0
                )
        if mask is not None:
            labels.append(mask)
        evidence = dict(
            image=row["image"], truth=row["truth"], ms=record["ms"], methods={}
        )
        if row.get("family"):
            evidence["family"] = row["family"]
        with np.load(BytesIO(blob), allow_pickle=False) as archive:
            for name, threshold in cfg["thresholds"].items():
                field = archive[name]
                value = summary(field)
                if value != record["scores"][name]:
                    raise ValueError("Changed score")
                x, y = cv2.minMaxLoc(field)[3]
                result = dict(score=value, flagged=value > threshold, peak=[x, y])
                evidence["methods"][name] = result
                if mask is not None:
                    fields[name].append(field)
                    if mask.any():
                        selected = (field > np.float64(threshold)) & result["flagged"]
                        result.update(
                            mask_hit=bool(mask[y, x]),
                            intersection=int((mask & selected).sum()),
                            union=int((mask | selected).sum()),
                        )
                if row.get("boxes"):
                    h, w = row["shape"]
                    u, v = (x + 0.5) * w / SIZE, (y + 0.5) * h / SIZE
                    result["box_hit"] = any(
                        a <= u < a + c and b <= v < b + d for a, b, c, d in row["boxes"]
                    )
        records.append(evidence)
    measures = operating_points(cfg, records)
    times = [r["ms"] for r in records]
    report = dict(
        lock=raw["lock"],
        status="SHADOW_ONLY",
        operating=measures,
        aupro30={k: aupro(vals, labels) for k, vals in fields.items()},
        p95_ms=float(np.percentile(times, 95)),
        images_per_sec=1000 / np.mean(times),
        records=records,
    )
    save(folder / "evaluation.json", report)
    return report
