import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import numpy as np
import cv2

from openinspect.learned import coreset, fit_bank
from openinspect.runtime import nearest_distances, patch_features
from openinspect.search import run
from tools.replay import replay


class PatchTests(unittest.TestCase):
    def test_nearest_matches_brute_force(self):
        rng = np.random.default_rng(8)
        bank = rng.normal(size=(55, 384)).astype(np.float32)
        query = rng.normal(size=(8, 384)).astype(np.float32)
        query[2] = bank[1]
        expected = np.linalg.norm(query[:, None] - bank[None, :], axis=2).min(axis=1)
        np.testing.assert_allclose(nearest_distances(query, bank), expected)

    def test_coreset_is_bounded_and_repeatable(self):
        data = np.random.default_rng(2).normal(size=(130, 384)).astype(np.float32)
        samples = coreset(data, 23)
        np.testing.assert_array_equal(samples, coreset(data, 23))
        self.assertEqual(len(samples), 23)
        self.assertEqual(len(coreset(np.ones((8, 384), np.float32))), 1)

    def test_bad_embeddings_and_defects_rejected(self):
        session = Mock()
        session.run.return_value = [np.full((1, 384, 20, 20), np.nan, np.float32)]
        with self.assertRaisesRegex(ValueError, "feature map"):
            patch_features(np.zeros((64, 64), np.uint8), {"session": session})
        with self.assertRaisesRegex(ValueError, "good fit"):
            fit_bank([Mock(label="defect")], {}, {})

    @unittest.skipUnless(
        importlib.util.find_spec("onnx") and importlib.util.find_spec("onnxruntime"),
        "Optional ONNX integration",
    )
    def test_onnx_export_and_replay(self):
        # Tiny contract fixture avoids downloading pretrained weights in CI.
        import onnx
        from onnx import helper as h, TensorProto

        graph = h.make_graph(
            [
                h.make_node(
                    "AveragePool",
                    ["gray"],
                    ["pooled"],
                    kernel_shape=[8, 8],
                    strides=[8, 8],
                ),
                h.make_node("Expand", ["pooled", "shape"], ["patches"]),
            ],
            "contract",
            [h.make_tensor_value_info("gray", TensorProto.FLOAT, [1, 1, 160, 160])],
            [h.make_tensor_value_info("patches", TensorProto.FLOAT, [1, 384, 20, 20])],
            [h.make_tensor("shape", TensorProto.INT64, [4], [1, 384, 20, 20])],
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "input"
            encoder = Path(tmp) / "encoder.onnx"
            onnx.save(
                h.make_model(
                    graph, opset_imports=[h.make_opsetid("", 17)], ir_version=8
                ),
                encoder,
            )
            rng = np.random.default_rng(88)
            for split in ("fit", "validation", "test"):
                for label in ["good"] if split == "fit" else ["good", "defect"]:
                    folder = root / split / label
                    folder.mkdir(parents=True)
                    count = (
                        59
                        if split == "test" and label == "good"
                        else 29
                        if split == "test"
                        else 3
                    )
                    for i in range(count):
                        im = rng.integers(100, 110, (80, 80), dtype=np.uint8)
                        if label == "defect":
                            im[20:45, 30:55] = 200
                        cv2.imwrite(str(folder / f"{i}.png"), im)
            limits = dict(min_recall=0.9, max_false=0.05, max_ms=10000)
            out = Path(tmp) / "out"
            result = run(root, out, limits, encoder=encoder, learned_only=True)
            self.assertEqual(result["status"], "QUALIFIED")
            self.assertEqual(
                json.loads((out / "locked.json").read_text())["method"], "patchcore"
            )
            self.assertIn("onnxruntime", (out / "runner/requirements.txt").read_text())
            replay(root, out)
            blocked = Path(tmp) / "blocked"
            result = run(
                root,
                blocked,
                dict(limits, max_ms=1e-8),
                encoder=encoder,
                learned_only=True,
            )
            self.assertEqual(result["status"], "HOLD")
            self.assertFalse((blocked / "runner.zip").exists())
