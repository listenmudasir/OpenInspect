import csv
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZIP_STORED, ZipFile

import cv2
import numpy as np

from openinspect.data import dataset
from openinspect.runtime import NAMES, evaluate, read, decide
from openinspect.search import run, fit, metrics, tune, rank, failures
from tools.check_repeat import compare
from tools.replay import replay


class RunTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.base = self.work / "input"
        self.out = self.work / "out"
        self.limits = dict(min_recall=0.9, max_false=0.2, max_ms=10000)
        rng = np.random.default_rng(27)
        for split in ["fit", "validation", "test"]:
            for label in ["good"] if split == "fit" else ["defect", "good"]:
                folder = self.base / split / label
                folder.mkdir(parents=True)
                for i in range(6):
                    a = rng.integers(175, 185, (72, 96), dtype=np.uint8)
                    a[8:15, 10:25] = 120
                    if label == "defect":
                        a[27:47, 37:57] = 10
                    cv2.imwrite(str(folder / f"{i}.png"), a)

    def test_hold_test_cannot_promote_runner(self):
        original = self.base / "test"
        (original / "good").rename(original / "tmp")
        (original / "defect").rename(original / "good")
        (original / "tmp").rename(original / "defect")
        self.assertEqual(run(self.base, self.out, self.limits)["status"], "HOLD")
        self.assertTrue((self.out / "locked.json").exists())
        self.assertFalse((self.out / "runner.zip").exists())

    def test_standalone_replay(self):
        s = run(self.base, self.out, self.limits)
        self.assertEqual(s["status"], "QUALIFIED")
        self.assertEqual(len(s["trials"]), 6)
        replay(self.base, self.out)

    def test_margins_original_and_shaded(self):
        self.check_margins("original")
        for label in ("good", "defect"):
            path = self.base / "validation" / label / "0.png"
            image = read(path)
            image[50:65, 10:25] = 155
            cv2.imwrite(str(path), image)
        self.check_margins("shaded")

    def check_margins(self, fixture):
        for method, name in list(NAMES.items()):
            with (
                self.subTest(method=method),
                patch.dict(NAMES, {method: name}, clear=True),
            ):
                out = self.work / fixture / method
                result = run(self.base, out, self.limits)
                with (out / "validation.csv").open() as f:
                    rows = list(csv.DictReader(f))
                top = max(float(r["score"]) for r in rows if r["truth"] == "good")
                hit = min(
                    float(r["score"])
                    for r in rows
                    if r["truth"] == "defect" and r["decision"] == "REVIEW"
                )
                threshold = result["threshold"]
                self.assertLess(top, threshold)
                self.assertLess(threshold, hit)
                self.assertAlmostEqual(threshold, (top + hit) / 2)
                self.assertEqual(result["status"], "QUALIFIED", result["failed_test"])

    def test_threshold_ties(self):
        rows = [
            dict(score=x, truth=t, ms=0.01, read_and_score_ms=0.02)
            for x, t in [(1, "good"), (2, "good"), (2, "defect"), (3, "defect")]
        ]
        t = tune(rows, 0)
        self.assertEqual(decide(t, t), "CLEAR")
        self.assertEqual(metrics(rows, t)["recall"], 0.5)
        self.assertEqual(metrics(rows, t)["fp"], 0)

    def test_no_detectable_defect(self):
        rows = [dict(score=x, truth=t) for x, t in [(3, "good"), (2, "defect")]]
        self.assertEqual(tune(rows, 0), 3)

    def test_latency_is_only_a_gate(self):
        def candidate(method, ms):
            m = dict(recall=1, false_call=0, p95_ms=0.1, read_and_score_p95_ms=ms)
            return dict(method=method, validation=m, failed=failures(m, self.limits))

        fast = candidate("blur", 1)
        self.assertLess(rank(candidate("tolerance", 100)), rank(fast))
        self.assertGreater(rank(candidate("tolerance", 10001)), rank(fast))

    def test_repeat_export(self):
        other = self.work / "again"
        for folder in (self.out, other):
            run(self.base, folder, self.limits)
        compare(self.out, other)
        with ZipFile(self.out / "runner/parameters.npz") as params:
            self.assertTrue(params.namelist())
            for entry in params.infolist():
                self.assertEqual(entry.compress_type, ZIP_STORED)
        with ZipFile(self.out / "runner.zip") as runner:
            for entry in runner.infolist():
                self.assertEqual(entry.create_system, 3)
                self.assertEqual(entry.external_attr >> 16, 0o644)

    def test_binary_noise_and_cutoff(self):
        with patch.dict(NAMES, {"binary": NAMES["binary"]}, clear=True):
            s = run(self.base, self.out, self.limits, binary_cutoff=100)
        recipe = json.loads((self.out / "runner/recipe.json").read_text())
        self.assertEqual(recipe["binary_cutoff"], 100)
        ref = np.full((72, 96), 250, np.uint8)
        ref[:10] = 5
        im = ref.copy()
        im[35, 40] = 0

        def verdict():
            value, _, _ = evaluate("binary", im, None, recipe, {"reference": ref})
            return decide(value, s["threshold"])

        self.assertEqual(verdict(), "CLEAR")
        im[20:50, 20:50] = 115
        self.assertEqual(verdict(), "CLEAR")
        recipe["binary_cutoff"] = 127
        self.assertEqual(verdict(), "REVIEW")

    def test_group_leak(self):
        with (self.base / "groups.csv").open("w") as f:
            writer = csv.writer(f)
            writer.writerow(["image", "group"])
            for p in self.base.rglob("*.png"):
                writer.writerow([p.relative_to(self.base).as_posix(), "same"])
        with self.assertRaisesRegex(ValueError, "Group crosses"):
            dataset(self.base)

    def test_duplicate_pixels(self):
        shutil.copyfile(self.base / "fit/good/1.png", self.base / "test/good/2.png")
        with self.assertRaisesRegex(ValueError, "Duplicate capture"):
            dataset(self.base)

    def test_invalid_capture(self):
        path = self.base / "test/good/4.png"
        path.write_bytes(b"corrupt")
        with self.assertRaises(ValueError):
            read(path)

    def test_dimensions(self):
        cv2.imwrite(str(self.base / "test/good/4.png"), np.zeros((31, 32), np.uint8))
        with self.assertRaisesRegex(ValueError, "dimensions"):
            dataset(self.base)

    def test_roi_and_no_overwrite(self):
        with self.assertRaisesRegex(ValueError, "ROI"):
            run(self.base, self.out, self.limits, [0, 0, 2, 1])
        self.out.mkdir()
        with self.assertRaisesRegex(ValueError, "fresh"):
            run(self.base, self.out, self.limits)

    def test_all_scores_include_roi_coordinates(self):
        splits, cfg, _ = dataset(self.base)
        cfg["roi"] = [10, 8, 80, 60]
        params = fit(splits["fit"], cfg)
        for method in NAMES:
            image, ref = splits["test"][-1].load()
            value, (x, y), heat = evaluate(method, image, ref, cfg, params)
            self.assertEqual(heat.shape, (60, 80))
            self.assertEqual(value, heat[y - 8, x - 10])
            with self.assertRaisesRegex(ValueError, "Flat"):
                evaluate(method, image * 0, None, cfg, params)

    def test_latency_limit(self):
        limits = dict(self.limits, max_ms=0.0000001)
        s = run(self.base, self.out, limits)
        self.assertEqual(s["status"], "HOLD")
        self.assertIn("latency", s["trials"][0]["failed"])

    def test_failed_checksum(self):
        result = run(self.base, self.out, self.limits)
        self.assertEqual(result["status"], "QUALIFIED", result["failed_test"])
        directory = self.out / "runner"
        (directory / "parameters.npz").write_bytes(b"broken")
        result = subprocess.run(
            [sys.executable, "inspect_image.py", str(self.base / "test/defect")],
            cwd=directory,
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("checksum", result.stderr)

    def test_paired(self):
        for i, p in enumerate(list(self.base.rglob("*.png"))):
            target = self.base / "references" / p.relative_to(self.base)
            target.parent.mkdir(parents=True, exist_ok=True)
            im = read(p)
            im[27:47, 37:57] = 180
            im[0, 0] = i
            cv2.imwrite(str(target), im)
        result = run(self.base, self.out, self.limits)
        self.assertTrue(result["paired"])
        replay(self.base, self.out)
        folder = self.out / "runner"
        cmd = [sys.executable, "inspect_image.py", str(self.base / "test/good/0.png")]
        self.assertEqual(
            subprocess.run(cmd, cwd=folder, capture_output=True).returncode, 1
        )
        bad = subprocess.run(
            cmd + ["--references", str(self.base / "test/good")],
            cwd=folder,
            capture_output=True,
            text=True,
        )
        self.assertEqual(json.loads(bad.stdout)["decision"], "ERROR")
