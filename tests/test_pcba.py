import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from openinspect.board_design import design
from openinspect.pcba import Board, calibrate, run
from tools.pcba_demo import generate, render, substrate


class AssemblyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name) / "assembly"
        generate(cls.root)
        cls.board = Board(cls.root)

    def test_five_fault_families(self):
        out = self.root / "report"
        result = run(self.root, self.root / "captures", out, self.root / "truth.csv")
        self.assertEqual(result["counts"], dict(CLEAR=6, REVIEW=36, ERROR=0))
        html = (out / "review.html").read_text()
        self.assertEqual(html.count("data:image/png;base64,"), 72)
        self.assertIn("U1 · marking", html)
        metrics = result["evidence"]
        self.assertEqual(metrics["good_nonclear"], 0)
        self.assertEqual(len(metrics["by_ref"]), 9)
        self.assertEqual(len(metrics["by_family"]), 5)
        for item in metrics["by_family"].values():
            self.assertEqual(item["tested"], item["correct"])
            self.assertLess(item["lower_95"], 1)
        rows = json.loads((out / "boards.json").read_text())
        issues = [s for r in rows for s in r["sites"] if s["findings"]]
        self.assertEqual(sum(len(s["findings"]) for s in issues), 36)
        for s in issues:
            if "displaced" in s["findings"]:
                self.assertAlmostEqual(s["dx_mm"], 7 / 16, delta=0.07)
                self.assertAlmostEqual(s["dy_mm"], 0, delta=0.07)
            if "marking" in s["findings"]:
                self.assertNotEqual(s["expected_mark"], s["observed_mark"])

    def test_missing_weak_and_corrupt_evidence(self):
        captures = self.root / "invalid"
        captures.mkdir()
        (captures / "bad.png").write_bytes(b"broken")
        for level in [0, 255]:
            cv2.imwrite(
                str(captures / f"{level}.png"), np.full((608, 800), level, np.uint8)
            )
        im = render(substrate())
        im[:60, :60] = 75
        cv2.imwrite(str(captures / "mark.png"), im)
        self.assertEqual(
            run(self.root, captures, self.root / "errors")["counts"]["ERROR"], 4
        )
        self.assertEqual(self.board.inspect(captures / "absent.png")["status"], "ERROR")
        with self.assertRaisesRegex(ValueError, "roster"):
            run(self.root, captures, self.root / "bad-report", self.root / "truth.csv")

    def test_site_uncertainty_and_limit(self):
        im = render(substrate())
        site = next(s for s in self.board.sites if s.ref == "R1")
        im[120:165, 110:210] = 75
        self.assertEqual(site.inspect(im[16:-16, 16:-16])["findings"], ["unmatched"])
        im = render(substrate())
        for offset, label in [(2, []), (4, ["borderline"]), (5, ["displaced"])]:
            moved = im.copy()
            moved[120:165, 110:210] = np.roll(im[120:165, 110:210], offset, axis=1)
            self.assertEqual(site.inspect(moved[16:-16, 16:-16])["findings"], label)

    def test_bad_calibration(self):
        for marks in (
            [[0, 0, 0, 0], [1, 1, 16, 16], [2, 2, 32, 32]],
            [[0, 0, 0, 0], [1, 0, 16, 0], [0, 1, 0, -50]],
        ):
            with self.assertRaises(ValueError):
                calibrate(marks)

    def test_bad_design(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "bom.csv").write_text("Ref,Value,Package\nR1,10k,R\n")
            for rows in [
                "R1,1,2,0,bottom",
                "R2,1,2,0,top",
                "R1,nan,2,0,top",
                "R1,1,2,0,top\nR1,1,2,0,top",
            ]:
                (p / "placements.csv").write_text("Ref,PosX,PosY,Rot,Side\n" + rows)
                with self.assertRaises(ValueError):
                    design(p)

    @unittest.skipUnless(importlib.util.find_spec("gerbonara"), "requires gerber extra")
    def test_component_layer(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "bom.csv").write_text("Ref,Value,Package\nR1,10k,R\n")
            (p / "components.gbr").write_text("""%TF.FileFunction,Component,L1,Top*%
%FSLAX46Y46*%
%MOMM*%
%TA.AperFunction,ComponentMain*%
%ADD10C,0.300*%
%TD*%
D10*
%TO.C,R1*%
%TO.CRot,90*%
X22000000Y21000000D03*
%TD*%
M02*
""")
            self.assertEqual(design(p)[0][2], (22.0, 21.0, 90.0))
            (p / "placements.csv").write_text("Ref,PosX,PosY,Rot,Side\nR1,22,22,90,top")
            with self.assertRaisesRegex(ValueError, "disagrees"):
                design(p)
