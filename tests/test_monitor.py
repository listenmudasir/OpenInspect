from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, redirect_stdout
from io import StringIO
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from openinspect.ledger import Station, connect, initialize, review, verify
from openinspect.monitor import history, ingest, snapshot, summary
from tools.discovery_audit import evaluate


class ShadowTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "events.db"
        self.runner = Path("docs/runner.zip")
        self.recipe_id = initialize(self.path, self.runner, "test operator")
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        self.input = Path("examples/images")
        self.station = Station(self.db, self.input)
        self.event = dict(
            part="P1",
            line="A",
            lot="B",
            capture="2026-05-01T08:01:00+08:00",
            image="J8-t049.png",
        )

    def test_retries_restart_and_conflicts(self):
        row = self.station.process(self.event)
        self.assertEqual(row["decision"], "REVIEW")
        self.assertEqual(row["pattern"], 1)
        with closing(connect(self.path)) as db:
            other = Station(db, self.input)
            self.assertEqual(other.process(self.event), dict(row, replayed=True))
            with self.assertRaisesRegex(ValueError, "reused"):
                other.process(dict(self.event, lot="changed"))
            self.assertEqual(summary(db)["total"], 1)
            self.assertEqual(
                summary(db)["events"][0]["capture"], "2026-05-01T00:01:00.000000+00:00"
            )
            self.assertEqual(verify(db)["patterns"], 1)

    def test_concurrent_duplicate_commits_once(self):
        def submit(_):
            with closing(connect(self.path)) as db:
                return Station(db, self.input).process(self.event)

        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(submit, range(8)))
        self.assertEqual(sum(r.get("replayed", False) for r in results), 7)
        self.assertEqual(verify(self.db)["scored"], 1)

    def test_event_failure_rolls_back_group(self):
        self.db.execute(
            "CREATE TRIGGER fail BEFORE INSERT ON events BEGIN SELECT RAISE(ABORT,'write failure'); END"
        )
        with self.assertRaises(sqlite3.DatabaseError):
            self.station.process(self.event)
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM patterns").fetchone()[0], 0
        )

    def test_missing_timeout_and_invalid_input(self):
        self.assertEqual(
            self.station.process(dict(self.event, image="../outside.png"))["decision"],
            "ERROR",
        )
        with patch("openinspect.ledger.perf_counter", side_effect=[0, 3]):
            row = self.station.process(dict(self.event, part="P2"))
        self.assertEqual(row["decision"], "ERROR")
        self.assertNotIn("score", row)
        self.assertEqual(verify(self.db)["patterns"], 0)
        with self.assertRaises(ValueError):
            review(self.db, 1, 0, "QA", "good", "invalid")
        out = StringIO()
        with redirect_stdout(out):
            code = ingest(
                self.station,
                [
                    "{}",
                    "{",
                    json.dumps(dict(self.event, part="P3", image="J8-t001.png")),
                ],
            )
        self.assertEqual(code, 1)
        rows = list(map(json.loads, out.getvalue().splitlines()))
        self.assertTrue(rows[0]["unrecorded"])
        self.assertEqual(rows[-1]["decision"], "CLEAR")

    def test_evidence_integrity(self):
        self.station.process(self.event)
        with self.db:
            self.db.execute("UPDATE events SET original=x'1234'")
        with self.assertRaisesRegex(ValueError, "Evidence changed"):
            verify(self.db)

    def test_confidence_rechecked_at_approval(self):
        from openinspect.ledger import check_qualification

        with ZipFile(self.runner) as src:
            recipe = json.loads(src.read("recipe.json"))
        check_qualification(recipe)
        recipe["test_counts"] = dict(tp=48, fn=0, fp=0, tn=48)
        with self.assertRaisesRegex(ValueError, "confidence gates"):
            check_qualification(recipe)
        del recipe["test_counts"]
        with self.assertRaisesRegex(ValueError, "Missing"):
            check_qualification(recipe)

    def test_approval_and_integrity(self):
        with self.assertRaises(FileExistsError):
            initialize(self.path, self.runner, "operator")
        with self.assertRaises(ValueError):
            initialize(self.root / "bad.db", self.runner, " ")
        with ZipFile(self.runner) as src, ZipFile(self.root / "held.zip", "w") as dst:
            for name in src.namelist():
                data = src.read(name)
                if name == "recipe.json":
                    data = data.replace(b"QUALIFIED", b"HOLD")
                dst.writestr(name, data)
        with self.assertRaisesRegex(ValueError, "Unqualified"):
            initialize(self.root / "bad.db", self.root / "held.zip", "QA")
        with self.db:
            self.db.execute("UPDATE station SET digest='broken'")
        with self.assertRaisesRegex(ValueError, "modified"):
            Station(self.db, self.input)

    def test_review_history_preserves_decision_and_handles_race(self):
        self.station.process(self.event)
        review(self.db, 1, 0, "First", "good", "fixture mark")
        with self.assertRaisesRegex(ValueError, "Stale"):
            review(self.db, 1, 0, "Other", "defect", "outdated")
        review(self.db, 1, 1, "QA", "uncertain", "needs measurement")
        self.assertEqual(
            [x["label"] for x in history(self.db, 1)], ["good", "uncertain"]
        )
        item = summary(self.db)["events"][0]
        self.assertEqual(
            (item["decision"], item["revision"], item["label"]),
            ("REVIEW", 2, "uncertain"),
        )

    def test_snapshot_escaping_and_selection(self):
        self.station.process(dict(self.event, part="</script><script>bad()"))
        path = self.root / "summary.html"
        snapshot(self.db, path, "shift")
        self.assertNotIn("</script><script>bad()", path.read_text())
        with self.assertRaises(FileExistsError):
            snapshot(self.db, path, "shift")

    def test_pair_metrics(self):
        result = evaluate({1: ["A", "A", "B"], 2: ["B"]})
        self.assertEqual(result["precision"], 1 / 3)
        self.assertEqual(result["recall"], 1 / 2)
        self.assertIsNone(evaluate({})["precision"])


class TrendTests(unittest.TestCase):
    def test_per_line_scored_windows_and_latest_labels(self):
        from openinspect.trends import compare_blocks

        rows = [
            dict(
                line="A",
                decision="CLEAR",
                label="defect",
                score=0,
                pattern=None,
                capture=i,
            )
            for i in range(95)
        ]
        rows.append(dict(line="A", decision="ERROR"))
        rows.extend(
            dict(
                line="A",
                decision="REVIEW",
                label="good",
                score=1,
                pattern=3,
                capture=96 + i,
            )
            for i in range(5)
        )
        rows.append(dict(line="B", decision="ERROR"))
        report = compare_blocks(rows)
        a = report["A"]
        self.assertEqual(a["scored"], 100)
        self.assertEqual(a["errors"], 1)
        self.assertEqual(a["qa_false_calls"], 5)
        self.assertEqual(a["qa_misses"], 95)
        self.assertTrue(a["comparison"]["rate_alert"])
        self.assertEqual(a["comparison"]["emerging"], [{"pattern": 3, "count": 5}])
        self.assertIsNone(report["B"]["comparison"])
        self.assertIsNone(compare_blocks(rows[1:])["A"]["comparison"])
        rows[0].update(decision="REVIEW", pattern=3)
        check = compare_blocks(rows)["A"]["comparison"]
        self.assertFalse(check["rate_alert"])
        self.assertEqual(check["emerging"], [])
