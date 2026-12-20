import csv
from pathlib import Path
import tempfile
import unittest

import cv2
import numpy as np

from tools.prepare_visa import prepare


class PrepareVisaTests(unittest.TestCase):
    def test_splits_official_test_deterministically_without_train_leakage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()
            split_file = root / "1cls.csv"
            rows = []
            for i in range(6):
                image = np.full((32, 32), 90 + i, np.uint8)
                path = f"pcb1/train/{i}.png"
                (source / Path(path).parent).mkdir(parents=True, exist_ok=True)
                cv2.imwrite(str(source / path), image)
                rows.append(["pcb1", "train", "normal", path, ""])
            for label, folder in (("normal", "Normal"), ("anomaly", "Anomaly")):
                for i in range(8):
                    image = np.full((32, 32), 120 + i, np.uint8)
                    if label == "anomaly":
                        image[8:16, 8:16] = 10
                    path = f"pcb1/test/{folder}/{i}.png"
                    (source / Path(path).parent).mkdir(parents=True, exist_ok=True)
                    cv2.imwrite(str(source / path), image)
                    mask = ""
                    if label == "anomaly":
                        mask = f"pcb1/masks/{i}.png"
                        (source / Path(mask).parent).mkdir(parents=True, exist_ok=True)
                        cv2.imwrite(str(source / mask), np.ones((32, 32), np.uint8))
                    rows.append(["pcb1", "test", label, path, mask])
            with split_file.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["object", "split", "label", "image", "mask"])
                writer.writerows(rows)

            out = root / "prepared"
            result = prepare(source, split_file, "pcb1", out)
            self.assertEqual(result["counts"]["fit"]["good"], 6)
            self.assertEqual(result["counts"]["validation"], {"good": 4, "defect": 4})
            self.assertEqual(result["counts"]["test"], {"good": 4, "defect": 4})

            with (out / "groups.csv").open() as stream:
                entries = list(csv.DictReader(stream))
            self.assertEqual(len(entries), 22)
            self.assertEqual(len({row["group"] for row in entries}), 22)
            self.assertTrue((out / "source_manifest.csv").is_file())

    def test_rejects_source_path_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()
            split_file = root / "1cls.csv"
            with split_file.open("w", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(["object", "split", "label", "image", "mask"])
                writer.writerow(["pcb1", "train", "normal", "../outside.png", ""])
                for i in range(6):
                    writer.writerow(["pcb1", "test", "normal", f"test/n{i}.png", ""])
                    writer.writerow(
                        ["pcb1", "test", "anomaly", f"test/a{i}.png", f"mask/{i}.png"]
                    )
            with self.assertRaisesRegex(ValueError, "escapes root"):
                prepare(source, split_file, "pcb1", root / "prepared")
