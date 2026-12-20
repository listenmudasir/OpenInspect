"""Offline top-side assembly inspection against a taught board."""

import argparse
import hashlib
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np

from .board_design import design, number, table
from .runtime import register
from .pcba_report import page, review, thumbnail
from .search import clopper_pearson_lower, clopper_pearson_upper


def read(path):
    data = path.read_bytes()
    frame = (
        cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
        if data
        else None
    )
    if frame is None:
        raise ValueError(f"Unreadable frame {path.name}")
    return frame, hashlib.sha256(data).hexdigest()


def calibrate(marks):
    points = np.asarray(marks, dtype=float)
    if (
        points.ndim != 2
        or points.shape[1] != 4
        or len(points) < 3
        or not np.isfinite(points).all()
    ):
        raise ValueError("Need three or more [x_mm,y_mm,x_px,y_px] fiducials")
    xy = points[:, :2] * [1, -1]
    uv = points[:, 2:]
    a = xy - xy.mean(0)
    b = uv - uv.mean(0)
    if np.linalg.matrix_rank(a) < 2 or np.linalg.cond(a) > 20:
        raise ValueError("Poor fiducial geometry")
    c = np.sum(a * b) / np.sum(a * a)
    s = np.sum(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]) / np.sum(a * a)
    matrix = np.array([[c, -s], [s, c]])
    origin = uv.mean(0) - matrix @ xy.mean(0)
    if math.hypot(c, s) <= 0 or np.linalg.norm(a @ matrix.T - b, axis=1).max() > 1:
        raise ValueError("Inconsistent fiducial calibration")
    return origin, matrix, math.hypot(c, s)


def correlation(a, b):
    return float(cv2.matchTemplate(a, b, cv2.TM_CCOEFF_NORMED)[0, 0])


def center(image, w, h):
    y, x = (image.shape[0] - h) // 2, (image.shape[1] - w) // 2
    return image[y : y + h, x : x + w]


class Site:
    def __init__(self, part, rule, board, golden, bare):
        self.ref, row, (x, y, angle) = part
        self.position = [x, y]
        self.code = row.get("Marking", "")
        self.package = row["Package"]
        self.catalog = board.catalog.setdefault(self.package, {})
        self.scale = board.scale
        self.xy = board.origin + board.matrix @ [x, -y]
        angle = math.radians(angle)
        c, s = math.cos(angle), math.sin(angle)
        self.axes = np.array([[c, s], [-s, c]])
        self.direction = board.matrix @ self.axes / self.scale
        self.limit = number(rule["tolerance_mm"], "tolerance")
        self.minimum = number(rule["min_match"], "match")
        self.polar = rule["polarized"]
        self.search = round(number(rule["search_mm"], "search") * self.scale)
        if (
            type(self.polar) is not bool
            or not 0 < self.minimum < 1
            or not 1 < self.limit * self.scale < self.search - 1
        ):
            raise ValueError(
                f"{self.ref}: invalid settings or insufficient pixel resolution"
            )
        w, h = [
            2 * round(number(v, "size") * self.scale / 2) + 1 for v in rule["body_mm"]
        ]
        self.radius = max(w, h) // 2 + self.search
        if min(w, h) < 7 or np.any(
            np.minimum(self.xy, np.array(golden.shape[::-1]) - 1 - self.xy)
            < math.sqrt(2) * self.radius
        ):
            raise ValueError(f"{self.ref}: body too small or search region clipped")
        self.affine = np.column_stack(
            (self.direction, self.xy - self.direction @ [self.radius, self.radius])
        )
        self.grid_turns = None
        if np.array_equal(self.xy, np.round(self.xy)) and np.allclose(
            self.direction, np.round(self.direction), rtol=0, atol=1e-12
        ):
            self.grid_turns = round(
                math.atan2(self.direction[1, 0], self.direction[0, 0]) * 2 / math.pi
            )
        template = center(self.patch(golden), w, h).copy()
        self.bare = center(self.patch(bare), w, h).copy()
        if template.std() < 6 or cv2.absdiff(template, self.bare).mean() < 24:
            raise ValueError(f"{self.ref}: insufficient appearance evidence")
        self.templates = [
            cv2.rotate(template, i)
            for i in (
                cv2.ROTATE_90_COUNTERCLOCKWISE,
                cv2.ROTATE_180,
                cv2.ROTATE_90_CLOCKWISE,
            )
        ]
        if self.polar and correlation(template, self.templates[1]) > 0.90:
            raise ValueError(f"{self.ref}: ambiguous polarity")
        self.templates.insert(0, template)
        # A perfectly symmetric non-polar body has only two distinct poses.
        if not self.polar and np.array_equal(template, self.templates[2]):
            self.templates = self.templates[:2]
        if self.code and not self.polar:
            raise ValueError("Marked components require an oriented template")
        if bool(self.code) != ("mark_mm" in rule):
            raise ValueError(f"{self.ref}: marking rule and BOM disagree")
        if self.code:
            self.size = [
                2 * round(number(v, "mark size") * self.scale / 2) + 1
                for v in rule["mark_mm"]
            ]
            if (
                len(self.size) != 2
                or min(self.size) < 5
                or np.any(np.array(self.size) > [w, h])
            ):
                raise ValueError("Invalid mark size")
            code = center(template, *self.size)
            if code.std() < 8:
                raise ValueError("Unreadable golden marking")
            self.catalog.setdefault(self.code, []).append(code.copy())

    def patch(self, image):
        if self.grid_turns is not None:
            x, y = map(int, self.xy)
            r = self.radius
            patch = image[y - r : y + r + 1, x - r : x + r + 1]
            return (
                np.ascontiguousarray(np.rot90(patch, self.grid_turns))
                if self.grid_turns
                else patch
            )
        return cv2.warpAffine(
            image,
            self.affine,
            (2 * self.radius + 1,) * 2,
            flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP,
        )

    def inspect(self, image):
        patch = self.patch(image)
        h, w = self.templates[0].shape
        bare_error = float(cv2.absdiff(center(patch, w, h), self.bare).mean())
        result = dict(
            ref=self.ref,
            design_mm=self.position,
            expected_mark=self.code,
            nominal_px=self.xy.tolist(),
            bare_mae=bare_error,
            findings=[],
        )
        findings = result["findings"]
        if bare_error <= 10:
            findings.append("missing")
            return result
        candidates = []
        for i, t in enumerate(self.templates):
            th, tw = t.shape
            area = center(patch, tw + 2 * self.search, th + 2 * self.search)
            _, score, _, (u, v) = cv2.minMaxLoc(
                cv2.matchTemplate(area, t, cv2.TM_CCOEFF_NORMED)
            )
            candidates.append(
                (
                    score,
                    i,
                    u - self.search,
                    v - self.search,
                    area[v : v + th, u : u + tw],
                )
            )
        candidates.sort(key=lambda item: -item[0])
        best, i, u, v, match = candidates[0]
        result.update(match=best)
        if best < self.minimum or max(abs(u), abs(v)) >= self.search:
            findings.append("unmatched")
            return result
        if any(
            best - score < 0.035
            and (self.polar or (i - j) % 2 or abs(u - p) > 1 or abs(v - q) > 1)
            for score, j, p, q, _ in candidates[1:]
        ):
            findings.append("ambiguous")
            return result
        offset = self.axes @ [u, v] / self.scale
        distance = math.hypot(u, v) / self.scale
        result.update(
            dx_mm=float(offset[0]),
            dy_mm=float(-offset[1]),
            distance_mm=distance,
            tolerance_mm=self.limit,
            rotation_delta_deg=i * 90 if self.polar else i % 2 * 90,
        )
        if distance > self.limit:
            findings.append("displaced")
        elif distance + 1 / self.scale >= self.limit:
            findings.append("borderline")
        if i % 2:
            findings.append("rotation")
        elif self.polar and i == 2:
            findings.append("polarity")
        if self.code:
            observed = center(np.rot90(match, -i), *self.size)
            scores = sorted(
                (
                    (max(correlation(observed, t) for t in samples), label)
                    for label, samples in self.catalog.items()
                ),
                reverse=True,
            )
            score, label = scores[0]
            result["mark_score"] = score
            if score < 0.80 or (len(scores) > 1 and score - scores[1][0] < 0.08):
                findings.append("unreadable")
            else:
                result["observed_mark"] = label
                if label != self.code:
                    findings.append("marking")
        return result


class Board:
    def __init__(self, folder):
        plan = json.loads((folder / "board.json").read_text())
        self.revision = plan["revision"]
        if not isinstance(self.revision, str) or not self.revision.strip():
            raise ValueError("Missing revision")
        golden, _ = read(folder / "golden.png")
        bare, _ = read(folder / "empty.png")
        self.origin, self.matrix, self.scale = calibrate(plan["fiducials"])
        height, width = golden.shape
        margin = 16
        self.origin -= margin
        marks = []
        model = {}
        for i, (_, _, x, y) in enumerate(plan["fiducials"]):
            if (
                type(x) is not int
                or type(y) is not int
                or not 20 <= x < width - 20
                or not 20 <= y < height - 20
                or any(math.hypot(x - a - 10, y - b - 10) < 30 for a, b, _, _ in marks)
            ):
                raise ValueError("Invalid or overlapping fiducials")
            marks.append([x - 10, y - 10, 21, 21])
            model[f"mark_{i}"] = golden[y - 10 : y + 11, x - 10 : x + 11]
        self.model = model
        self.config = dict(
            shape=list(golden.shape),
            roi=[margin, margin, width - 2 * margin, height - 2 * margin],
            registration=dict(marks=marks, min_quality=0.85, max_shift=8),
        )
        golden, _ = register(golden, self.config, model)
        bare, _ = register(bare, self.config, model)
        self.golden = golden
        self.catalog = {}
        self.sites = []
        parts = design(folder)
        limits = plan.get("tolerances_mm", {})
        if not isinstance(limits, dict) or limits.keys() - {part[0] for part in parts}:
            raise ValueError("Unknown reference in tolerances_mm")
        for part in parts:
            rule = plan["packages"][part[1]["Package"]].copy()
            if part[0] in limits:
                rule["tolerance_mm"] = limits[part[0]]
            self.sites.append(Site(part, rule, self, golden, bare))
        for site in self.sites:
            if site.inspect(golden)["findings"] or site.inspect(bare)["findings"] != [
                "missing"
            ]:
                raise ValueError(f"{site.ref}: golden self-check failed")
        files = [
            "board.json",
            "bom.csv",
            "placements.csv",
            "components.gbr",
            "golden.png",
            "empty.png",
        ]
        manifest = {
            name: hashlib.sha256((folder / name).read_bytes()).hexdigest()
            for name in files
            if (folder / name).exists()
        }
        self.digest = hashlib.sha256(
            json.dumps(manifest, sort_keys=True).encode()
        ).hexdigest()

    def inspect(self, path, with_crops=False):
        start = time.perf_counter()
        row = dict(board=path.name, status="ERROR", sites=[])
        try:
            frame, row["sha256"] = read(path)
            aligned, row["alignment"] = register(frame, self.config, self.model)
            row["sites"] = [site.inspect(aligned) for site in self.sites]
            row["status"] = (
                "REVIEW" if any(s["findings"] for s in row["sites"]) else "CLEAR"
            )
        except (ValueError, OSError, cv2.error) as exc:
            row["error"] = str(exc)
        row["ms"] = (time.perf_counter() - start) * 1000
        if with_crops:
            for site, s in zip(self.sites, row["sites"]):
                if s["findings"]:
                    s["_images"] = [
                        thumbnail(site.patch(img)) for img in (self.golden, aligned)
                    ]
        return row


def evidence(rows, truth, refs):
    expected = {}
    for item in table(truth, "board ref family"):
        name, ref, family = (item[k] for k in ("board", "ref", "family"))
        if (
            name in expected
            or (family == "good" and ref)
            or (
                family != "good"
                and (
                    ref not in refs
                    or family
                    not in {"missing", "displaced", "rotation", "polarity", "marking"}
                )
            )
        ):
            raise ValueError(f"Invalid or duplicate truth for {name}")
        expected[name] = (ref, family)
    if expected.keys() != {row["board"] for row in rows}:
        raise ValueError("Truth must cover the exact capture roster")
    groups = {"by_ref": {r: [] for r in refs}, "by_family": {}}
    false_calls = good = escapes = 0
    for row in rows:
        ref, family = expected[row["board"]]
        if family == "good":
            good += 1
            false_calls += row["status"] != "CLEAR"
            continue
        escapes += row["status"] == "CLEAR"
        located = any(
            site["ref"] == ref and family in site["findings"] for site in row["sites"]
        )
        groups["by_ref"][ref].append(located)
        groups["by_family"].setdefault(family, []).append(located)
    for group in groups.values():
        for key, values in group.items():
            group[key] = dict(
                correct=sum(values),
                tested=len(values),
                lower_95=clopper_pearson_lower(sum(values), len(values))
                if values
                else None,
            )
    return dict(
        **groups,
        defective_clear=escapes,
        good=good,
        good_nonclear=false_calls,
        upper_95=clopper_pearson_upper(false_calls, good) if good else None,
    )


def run(folder, captures, out, truth=None):
    board = Board(folder)
    paths = sorted(captures.iterdir())
    if not paths or not all(p.is_file() for p in paths):
        raise ValueError("Supply a nonempty directory containing only captures")
    rows = []
    cards = []
    for path in paths:
        row = board.inspect(path, with_crops=True)
        cards.append(review(row))
        rows.append(row)
    times = [row["ms"] for row in rows if row["status"] != "ERROR"]
    summary = dict(
        revision=board.revision,
        design_sha256=board.digest,
        px_per_mm=board.scale,
        aligned_origin_px=board.origin.tolist(),
        counts={
            key: sum(row["status"] == key for row in rows)
            for key in ("CLEAR", "REVIEW", "ERROR")
        },
        p95_ms=float(np.percentile(times, 95)) if times else None,
        mode="offline",
    )
    if truth:
        summary["evidence"] = evidence(rows, truth, [site.ref for site in board.sites])
    out.mkdir(parents=True, exist_ok=False)
    for name, data in (("summary", summary), ("boards", rows)):
        (out / f"{name}.json").write_text(
            json.dumps(data, indent=2, allow_nan=False) + "\n"
        )
    (out / "review.html").write_text(page(summary, cards), encoding="utf-8")
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", type=Path)
    parser.add_argument("captures", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--truth", type=Path)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    try:
        summary = run(args.design, args.captures, args.out, args.truth)
    except (KeyError, ValueError, OSError, TypeError, cv2.error) as exc:
        parser.error(str(exc))
    print(json.dumps(summary, indent=2))
    return 2 if summary["counts"]["ERROR"] else int(bool(summary["counts"]["REVIEW"]))


if __name__ == "__main__":
    raise SystemExit(main())
