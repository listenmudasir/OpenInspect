import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from openinspect.foundation import SIZE
from openinspect.world import study
from openinspect.world_data import resolve, validate
from openinspect.world_metrics import (
    auroc,
    aupro,
    clopper_pearson_lower,
    clopper_pearson_upper,
    evaluate,
)


class FakeBackend:
    info = {"models": {"test-backend": "fixture"}}

    def prepare(self, references, normal="", defect=""):
        self.references = references
        self.prompts = (normal, defect)

    def maps(self, image):
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        field = cv2.resize(
            gray.astype(np.float32) / 255, (SIZE, SIZE), interpolation=cv2.INTER_AREA
        )
        return {"bank": field}


class WorldTests(unittest.TestCase):
    def test_exact_one_sided_binomial_bounds(self):
        self.assertAlmostEqual(clopper_pearson_lower(29, 29), 0.9018553723)
        self.assertAlmostEqual(clopper_pearson_upper(0, 59), 0.0495076099)
        self.assertEqual(clopper_pearson_lower(0, 10), 0)
        self.assertEqual(clopper_pearson_upper(10, 10), 1)
        with self.assertRaises(ValueError):
            clopper_pearson_lower(11, 10)

    def test_rank_auc_handles_ties(self):
        rows = [
            {"score": score, "truth": truth}
            for truth, score in [
                ("defect", 2),
                ("defect", 1),
                ("good", 1),
                ("good", 0),
            ]
        ]
        self.assertEqual(auroc(rows), 0.875)

    def test_aupro_rewards_perfect_region_localization(self):
        mask = np.array([[1, 1], [0, 0]], dtype=bool)
        field = np.array([[1, 1], [0, 0]], dtype=np.float32)
        self.assertEqual(aupro([field], [mask]), 1.0)

    def test_study_accepts_an_injected_backend_but_remains_shadow_only(self):
        rng = np.random.default_rng(42)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            out = Path(tmp) / "study"
            rows = []

            def add(name, role, truth="good", defect=False):
                image = rng.integers(80, 120, (128, 128), dtype=np.uint8)
                if defect:
                    image[48:72, 48:72] = 235
                path = root / f"{name}.png"
                path.parent.mkdir(parents=True, exist_ok=True)
                self.assertTrue(cv2.imwrite(str(path), image))
                rows.append(
                    {
                        "product": "fixture",
                        "role": role,
                        "image": path.name,
                        "group": name,
                        "truth": truth,
                    }
                )

            add("reference", "reference")
            for index in range(19):
                add(f"cal-{index}", "calibration")
            add("test-good", "test")
            add("test-defect", "test", "defect", defect=True)

            backend = FakeBackend()
            study(backend, root, rows, out)
            report = evaluate(out, root)
            self.assertEqual(backend.prompts, ("", ""))
            self.assertEqual(report["status"], "SHADOW_ONLY")
            self.assertEqual(report["operating"]["bank"]["defects"], 1)
            self.assertNotIn("PASS", report["status"])

    def test_resolve_rejects_paths_outside_the_dataset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            root.mkdir()
            (Path(tmp) / "outside.png").write_bytes(b"outside")
            with self.assertRaises(ValueError):
                resolve(root, "../outside.png")

    def test_physical_groups_cannot_cross_study_roles(self):
        rng = np.random.default_rng(7)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            rows = []
            for name, role in (("reference", "reference"), ("test", "test")):
                image = rng.integers(80, 120, (128, 128), dtype=np.uint8)
                path = root / f"{name}.png"
                self.assertTrue(cv2.imwrite(str(path), image))
                rows.append(
                    {
                        "product": "fixture",
                        "role": role,
                        "image": path.name,
                        "group": "same-part",
                        "truth": "good",
                    }
                )
            with self.assertRaisesRegex(ValueError, "group crossing partitions"):
                validate(root, rows)


if __name__ == "__main__":
    unittest.main()
