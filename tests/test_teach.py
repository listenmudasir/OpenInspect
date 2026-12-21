from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import cv2
import numpy as np

from openinspect.camera import DirectoryCamera
from openinspect.pilot import reconcile
from openinspect.teach import calibrate, cutoff, decode, evaluate, fit, prepare
from openinspect.workbench import Station, png


def sample(number, damaged=False):
    rng = np.random.default_rng(21)
    im = np.zeros((200, 280, 3), np.uint8) + 45
    for x, y in rng.integers([55, 42], [220, 165], size=(45, 2)):
        cv2.circle(im, (int(x), int(y)), 6, (220, 135, 95), -1)
    if damaged:
        cv2.rectangle(im, (80, 60), (120, 92), (12, 230, 250), -1)
    noise = np.random.default_rng(number).integers(-2, 3, size=im.shape)
    return np.uint8(im + noise)


class TeachTest(unittest.TestCase):
    def test_rank_uses_unseen_sample_correction(self):
        with self.assertRaises(ValueError):
            cutoff(list(range(18)), 0.05)
        self.assertEqual(cutoff(list(range(19)), 0.05), 18)
        self.assertEqual(cutoff(list(range(39)), 0.05), 37)

    def test_calibration_is_disjoint_and_frozen(self):
        model = fit([sample(i) for i in range(4)])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            calibrate(model, [sample(2)] * 19)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            calibrate(model, [sample(9)] * 19)
        self.assertEqual(len(model["seen"]), 4)
        calibrate(model, [sample(i) for i in range(5, 24)])
        with self.assertRaises(ValueError):
            calibrate(model, [])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            evaluate(model, sample(11))
        normal = evaluate(model, sample(91))[0]["multiscale"]
        self.assertEqual(normal["status"], "NO_SIGNAL")
        damaged = cv2.flip(sample(77, True), -1)
        call = evaluate(model, damaged)[0]["multiscale"]
        self.assertEqual(call["status"], "REVIEW")
        x, y = call["capture_peak"]
        self.assertTrue(159 <= x <= 199 and 107 <= y <= 139)

    def test_bad_input_and_pose(self):
        m = fit([sample(i) for i in range(4)])
        for frame in [np.zeros_like(sample(2)), np.full_like(sample(2), 255)]:
            with self.assertRaises(ValueError):
                decode(png(frame))
        with self.assertRaises(ValueError):
            decode(b"corrupt")
        with self.assertRaises(ValueError):
            prepare(m, sample(5)[:-1])
        with self.assertRaises(ValueError):
            prepare(
                m,
                np.random.default_rng(7).integers(
                    0, 255, size=sample(5).shape, dtype=np.uint8
                ),
            )
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            fit([np.full_like(sample(4), 70)] * 3)

    def test_station_reload_integrity_and_camera(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            site = Station(root)
            for i in range(12):
                site.request("stage", png(sample(i)), {})
            handle = site.train(dict(count=3, total=12, name="PCB", alpha=0.1))
            key = handle["id"]
            self.assertEqual(site.models_list()["models"][0]["id"], key)
            src = root / "camera"
            src.mkdir()
            (src / "01.png").write_bytes(png(sample(50, True)))
            camera = DirectoryCamera(str(src), fps=100)
            camera.open()
            other = Station(root, camera)
            self.assertEqual(other.activate(key), handle)
            with self.assertRaises(ValueError):
                other.inspect(b"", "00", "wrong")
            for name in ["01", "02"]:
                result = other.inspect(None, name, key, True)
                if name == "01":
                    self.assertIn("camera", result["record"])
                    self.assertTrue(
                        (
                            other.batch / (result["record"]["evidence"] + "-source.png")
                        ).exists()
                    )
                else:
                    self.assertEqual(result["record"]["status"], "ERROR")
            self.assertEqual(
                other.inspect(b"invalid", "03", key)["record"]["status"], "ERROR"
            )
            self.assertEqual(
                len((other.batch / "records.jsonl").read_text().splitlines()), 3
            )
            (other.models / (key + ".npz")).write_bytes(b"invalid")
            with self.assertRaisesRegex(ValueError, "checksum"):
                other.activate(key)

    def test_first_view_and_reconciliation(self):
        with TemporaryDirectory() as d:
            records, plan, truth = [
                Path(d) / name for name in ["records.jsonl", "plan.csv", "truth.csv"]
            ]
            plan.write_text("source,part,lot\na,X,1\nb,X,1\nc,Y,2\n")
            truth.write_text(
                "part,truth,family,reviewer\nX,defect,pin,Q\nY,good,none,Q\n"
            )

            def row(key, score):
                return json.dumps(
                    dict(
                        model="a" * 64,
                        source=key,
                        score=score,
                        threshold=1,
                        sha256=sha256(key.encode()).hexdigest(),
                        status="REVIEW" if score > 1 else "NO_SIGNAL",
                    )
                )

            records.write_text("\n".join([row("b", 2), row("a", 1)]))
            result = reconcile(records, plan, truth)
            self.assertEqual(result["missing"], ["c"])
            self.assertIsNone(result["first_view"]["recall_lower_95"])
            records.write_text(records.read_text() + "\n" + row("c", 0))
            result = reconcile(records, plan, truth)
            self.assertEqual(result["status"], "SHADOW_ONLY")
            self.assertEqual(result["flipped_parts"], ["X"])
            self.assertEqual(result["first_view"]["flagged_defects"], 0)
            records.write_text(records.read_text() + "\n" + row("c", 2))
            with self.assertRaisesRegex(ValueError, "Duplicate"):
                reconcile(records, plan, truth)
