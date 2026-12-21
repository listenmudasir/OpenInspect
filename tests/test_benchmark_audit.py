import json
import shutil
import tempfile
import unittest
from pathlib import Path

from tools.audit_benchmarks import ROOT, audit, snapshot


class BenchmarkAuditTests(unittest.TestCase):
    def test_historical_status_is_distinct(self):
        item = audit(ROOT / "benchmarks/registered", "Registered", "", "Synthetic")
        self.assertEqual(item["original"], "QUALIFIED")
        self.assertEqual(item["status"], "HOLD")
        self.assertEqual(item["issues"], ["false-call confidence"])
        self.assertAlmostEqual(item["test"]["false_call_upper_95"], 0.06050341)

    def test_changed_records_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            study = Path(temp)
            for name in ("validation.csv", "test.csv", "results.json"):
                shutil.copyfile(ROOT / "docs" / name, study / name)
            self.assertEqual(
                audit(study, "Example", "", "Local")["status"], "QUALIFIED"
            )
            for name in ("validation.csv", "test.csv"):
                path = study / name
                text = path.read_text()
                for corrupted in (
                    text.replace(",CLEAR,", ",REVIEW,", 1),
                    text + text.splitlines()[1] + "\n",
                ):
                    path.write_text(corrupted)
                    with self.assertRaises(ValueError):
                        audit(study, "Example", "", "Local")
                path.write_text(text)
            path = study / "results.json"
            results = json.loads(path.read_text())
            results["test"]["read_and_score_p95_ms"] = 1.0
            path.write_text(json.dumps(results))
            with self.assertRaisesRegex(ValueError, "read_and_score_p95_ms"):
                audit(study, "Example", "", "Local")

    def test_private_snapshot_preserves_literal_filenames(self):
        names = ["</script><b>part</b>", 'board-"α".png']
        js = snapshot(names)
        self.assertNotIn("<", js)
        self.assertEqual(
            json.loads(js.removeprefix("const studies=").strip().removesuffix(";")),
            names,
        )
