"""Independent runner checks for registered cameras and bad inputs."""

import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import cv2
import numpy as np

from openinspect.search import run
from openinspect.runtime import register
from tools.replay import replay


class RegistrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.path = Path(temp.name)
        cls.root = cls.path / "study"
        cls.out = cls.path / "result"
        cls.marks = [[12, 12, 16, 16], [132, 92, 16, 16]]
        rng = np.random.default_rng(161)
        cls.target = rng.integers(45, 180, (120, 160), dtype=np.uint8)
        cls.roi = [38, 28, 84, 64]
        for split in ("fit", "validation", "test"):
            for label in ["good"] if split == "fit" else ["good", "defect"]:
                folder = cls.root / split / label
                folder.mkdir(parents=True)
                count = (
                    59
                    if split == "test" and label == "good"
                    else 29
                    if split == "test"
                    else 4
                )
                for i in range(count):
                    im = cv2.add(
                        cls.target, rng.integers(0, 4, cls.target.shape, dtype=np.uint8)
                    )
                    if label == "defect":
                        im[53:73, 70:90] = 10
                    shift = i % 4
                    shifted = cv2.copyMakeBorder(
                        im, shift, 0, shift, 0, cv2.BORDER_REPLICATE
                    )
                    cv2.imwrite(str(folder / f"{i}.png"), shifted)
        cls.summary = run(
            cls.root,
            cls.out,
            dict(min_recall=0.9, max_false=0.05, max_ms=10000),
            cls.roi,
            fiducials=cls.marks,
        )
        cls.runner = cls.out / "runner"
        with np.load(cls.runner / "parameters.npz") as f:
            cls.model = dict(f)

    def invoke(self, path, *args):
        cmd = [sys.executable, "inspect_image.py", str(path), *args]
        proc = subprocess.run(
            cmd, cwd=self.runner, text=True, capture_output=True, timeout=30
        )
        return proc.returncode, [json.loads(line) for line in proc.stdout.splitlines()]

    def test_export_and_coordinates(self):
        replay(self.root, self.out)
        code, (row,) = self.invoke(self.root / "test/defect/3.png")
        self.assertEqual(code, 2)
        self.assertEqual(row["shift_xy"], [3, 3])
        self.assertGreater(row["alignment_quality"], 0.95)
        self.assertEqual(row["capture_peak_xy"], [v + 3 for v in row["peak_xy"]])
        with (self.out / "test.csv").open() as stream:
            for r in csv.DictReader(stream):
                self.assertGreater(float(r["alignment_quality"]), 0.95)
                self.assertEqual(float(r["dx"]), int(Path(r["image"]).stem) % 4)

    def test_rigid_rotation(self):
        transform = cv2.getRotationMatrix2D((80, 60), 0.7, 1)
        image = cv2.warpAffine(self.target, transform, (160, 120))
        _, details = register(image, self.summary, self.model)
        self.assertAlmostEqual(details["rotation_deg"], -0.7, delta=0.35)

    def test_bad_frames_never_clear(self):
        folder = self.path / "bad"
        folder.mkdir()
        (folder / "corrupt.png").write_bytes(b"bad")
        dark = self.target % 8
        bad_mark = self.target.copy()
        bad_mark[12:28, 12:28] = 105
        conflict = self.target.copy()
        conflict[92:108, 136:152] = self.target[92:108, 132:148]
        for name, image in dict(
            dark=dark,
            saturated=255 - dark,
            flat=dark * 0,
            missing_mark=bad_mark,
            conflict=conflict,
            outside=np.roll(self.target, 9, axis=1),
        ).items():
            cv2.imwrite(str(folder / f"{name}.png"), image)
        code, rows = self.invoke(folder)
        self.assertEqual(code, 1)
        self.assertEqual(len(rows), 7)
        for row in rows:
            self.assertEqual(row["decision"], "ERROR", row)
            self.assertNotIn("score", row)

    def test_missing_file_and_late_result(self):
        for path, args in [
            (self.path / "absent.png", []),
            (self.root / "test/good/1.png", ["--timeout-ms", "0.000001"]),
        ]:
            code, (row,) = self.invoke(path, *args)
            self.assertEqual(code, 1)
            self.assertEqual(row["decision"], "ERROR")
            if args:
                self.assertIn("timeout", row["error"])

    def test_ambiguous_mark_and_clipped_region(self):
        im = self.target.copy()
        im[12:28, 32:48] = im[12:28, 12:28]
        config = dict(
            self.summary, registration=dict(self.summary["registration"], max_shift=24)
        )
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            register(im, config, self.model)
        with self.assertRaisesRegex(ValueError, "clip"):
            register(
                np.roll(self.target, 3, axis=1),
                dict(self.summary, roi=[0, 0, 160, 120]),
                self.model,
            )

    def test_bad_validation_blocks_export(self):
        from shutil import copytree

        root = self.path / "rejected"
        copytree(self.root, root)
        image = self.target.copy()
        image[12:28, 12:28] = 100
        cv2.imwrite(str(root / "validation/good/1.png"), image)
        out = self.path / "failed"
        with self.assertRaisesRegex(ValueError, "Registration"):
            run(root, out, self.summary["limits"], self.roi, fiducials=self.marks)
        self.assertFalse((out / "runner.zip").exists())
