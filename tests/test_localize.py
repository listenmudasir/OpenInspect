import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

import cv2
import numpy as np

from openinspect.compare import audit, workload
from openinspect.localize import auroc, load, study, summarize
from openinspect.local_review import regions, zone_plan, batch


class DenseTests(unittest.TestCase):
    def test_rank_ties_and_workload(self):
        data = [
            dict(score=s, truth=y, read_and_score_ms=1)
            for y, s in [("defect", 2), ("defect", 1), ("good", 1), ("good", 0)]
        ]
        self.assertEqual(auroc(data), 0.875)
        metrics = summarize(data, 1)
        self.assertEqual(
            workload(metrics, 200, 10),
            dict(missed=5, unnecessary_reviews=0, total_reviews=5),
        )
        with self.assertRaises(ValueError):
            workload(metrics, 50, 51)

    def test_zones_measure_actual_overlap(self):
        mask = np.zeros((80, 100), np.uint8)
        mask[8:12, 18:24] = 255
        mask[40:42, 30:32] = 255
        counts, findings = regions(mask, {"A": [0, 0, 20, 20], "B": [20, 0, 30, 20]}, 2)
        self.assertEqual(counts, {"A": 8, "B": 16})
        self.assertEqual(findings[0]["zones"], ["A", "B"])
        self.assertEqual(findings[0]["area_mm2"], 6)
        self.assertEqual(findings[1]["zones"], [])
        self.assertEqual(findings[1]["width_mm"], 1)

    def test_input_guards(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "frame.png"
            for im in [
                np.zeros((80, 90), np.uint8),
                np.full((80, 90), 255, np.uint8),
                np.zeros((80, 90, 4), np.uint8),
                np.ones((80, 90), np.uint16),
            ]:
                cv2.imwrite(str(path), im)
                with self.assertRaises(ValueError):
                    load(path, [80, 90])
            path.write_text('{"outside":[4,0,90,80]}')
            with self.assertRaises(ValueError):
                zone_plan(path, [80, 90])

    @unittest.skipUnless(
        importlib.util.find_spec("onnx") and importlib.util.find_spec("onnxruntime"),
        "optional ONNX contract",
    )
    def test_dataset_to_locked_replay(self):
        import onnx
        from onnx import helper as h, TensorProto as T

        graph = h.make_graph(
            [
                h.make_node("ReduceMean", ["rgb"], ["gray"], axes=[1], keepdims=1),
                h.make_node(
                    "AveragePool",
                    ["gray"],
                    ["pooled"],
                    kernel_shape=[8, 8],
                    strides=[8, 8],
                ),
                h.make_node("Transpose", ["pooled"], ["pixels"], perm=[0, 2, 3, 1]),
                h.make_node("Expand", ["pixels", "shape"], ["features"]),
            ],
            "test-contract",
            [h.make_tensor_value_info("rgb", T.FLOAT, [1, 3, 320, 320])],
            [h.make_tensor_value_info("features", T.FLOAT, [1, 40, 40, 224])],
            [h.make_tensor("shape", T.INT64, [4], [1, 40, 40, 224])],
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "data"
            encoder = root / "encoder.onnx"
            onnx.save(
                h.make_model(
                    graph, opset_imports=[h.make_opsetid("", 17)], ir_version=8
                ),
                encoder,
            )
            rng = np.random.default_rng(4)
            masks = root / "masks"
            for split in ("fit", "validation", "test"):
                for label in ("good",) if split == "fit" else ("good", "defect"):
                    path = source / split / label
                    path.mkdir(parents=True)
                    for i in range(6):
                        image = rng.integers(80, 100, (96, 96), np.uint8)
                        if label == "defect":
                            mask = np.zeros_like(image)
                            mask[22:45, 44:66] = 255
                            image[mask > 0] = 205
                            target = masks / split / label
                            target.mkdir(parents=True, exist_ok=True)
                            cv2.imwrite(str(target / f"{i}.png"), mask)
                        cv2.imwrite(str(path / f"{i}.png"), image)
            limits = dict(max_false=0.05, max_ms=10000, min_recall=0.9)
            out = root / "study"
            study(source, encoder, out, limits, masks)
            result = audit(out)
            self.assertEqual(result["status"], "HOLD")
            self.assertEqual(
                result["comparisons"]["masked"]["metrics"]["localized_reviews"], 6
            )
            self.assertFalse((out / "runner.zip").exists())
            repeat = batch(
                out, encoder, source, root / "replay", replay=True, masks=masks
            )
            self.assertEqual(repeat["errors"], 0)
            self.assertEqual(repeat["counts"]["REVIEW"], 6)
            another = root / "unlabeled"
            study(source, encoder, another, limits)
            self.assertEqual(audit(another)["primary"], "memory")
            with (
                np.load(out / "model.npz") as model,
                np.load(another / "model.npz") as base,
            ):
                np.testing.assert_array_equal(model["bank"], base["bank"])
            # Test annotations must not affect training, thresholds or predictions.
            corrupt = masks / "test/defect/0.png"
            cv2.imwrite(str(corrupt), np.zeros((96, 96), np.uint8))
            altered = root / "altered"
            study(source, encoder, altered, limits, masks)
            self.assertEqual(
                (out / "model.npz").read_bytes(), (altered / "model.npz").read_bytes()
            )
            self.assertEqual(
                audit(altered)["comparisons"]["masked"]["metrics"]["masks"], 5
            )
            for name in ["classical", "memory", "masked"]:
                self.assertEqual(
                    json.loads((out / "locked.json").read_text())["methods"][name][
                        "threshold"
                    ],
                    json.loads((altered / "locked.json").read_text())["methods"][name][
                        "threshold"
                    ],
                )
            (source / "test/good/3.png").unlink()
            rejected = batch(
                out, encoder, source, root / "changed", replay=True, masks=masks
            )
            self.assertEqual(rejected["errors"], 2)
            result_file = out / "results.json"
            original = result_file.read_text()
            result_file.write_text(original.replace("HOLD", "IMAGE_LIMITS_MET"))
            with self.assertRaisesRegex(ValueError, "Incorrect study status"):
                batch(out, encoder, source, root / "invalid-status", replay=True)
            result_file.write_text(original)
            (out / "test.csv").write_text("invalid")
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                audit(out)
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                batch(out, encoder, source, root / "invalid", replay=True)
