from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import cv2
import numpy as np

from openinspect.camera import (
    CameraError,
    Frame,
    GenICamCamera,
    PylonCamera,
    genicam_to_gray,
)
from openinspect.ledger import connect, initialize, verify
from openinspect.live import run_stream
from openinspect.reconcile import reconcile


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.path = self.root / "station.db"
        initialize(self.path, Path("docs/runner.zip"), "test")
        self.db = connect(self.path)
        self.addCleanup(self.db.close)
        self.image = cv2.imread("examples/images/J8-t001.png", 0)

    def stream(self, frames, timeout=2, run_id=None):
        source = Mock()
        source.grab.side_effect = frames
        output = StringIO()
        with (
            patch("openinspect.live.CameraSession", return_value=source),
            redirect_stdout(output),
        ):
            status = run_stream(
                self.path,
                self.root,
                "directory",
                "examples/images",
                len(frames),
                {},
                100,
                timeout,
                "A",
                "L1",
                run_id,
            )
        source.close.assert_called_once()
        return status, [json.loads(line) for line in output.getvalue().splitlines()]

    def test_slow_capture_never_recorded_clear(self):
        # Acquisition is already late before the frame reaches the detector.
        frame = Frame(self.image, "1", 1, "camera", {})
        with (
            patch("openinspect.live.time.perf_counter", side_effect=[10.0, 10.5]),
            patch("openinspect.ledger.perf_counter", return_value=10.4),
        ):
            status, rows = self.stream([frame], timeout=0.2)
        self.assertEqual(status, 1)
        result = json.loads(self.db.execute("SELECT result FROM events").fetchone()[0])
        self.assertEqual(result["decision"], "ERROR")
        self.assertEqual(rows[0]["decision"], result["decision"])
        self.assertNotIn("score", result)
        self.assertEqual(verify(self.db)["errors"], 1)

    def test_slow_insert_rolls_back_review_group(self):
        frame = Frame(
            cv2.imread("examples/images/J8-t049.png", 0), "1", 1, "camera", {}
        )
        with (
            patch("openinspect.live.time.perf_counter", side_effect=[10.0, 10.5]),
            patch("openinspect.ledger.perf_counter", side_effect=[10.05, 10.4]),
        ):
            status, rows = self.stream([frame], timeout=0.2)
        self.assertEqual(status, 1)
        self.assertEqual(rows[0]["decision"], "ERROR")
        self.assertEqual(verify(self.db)["patterns"], 0)

    def test_same_lot_restart_and_reconciliation(self):
        frame = Frame(self.image, "12", 10, "camera", {})
        first, a = self.stream([frame])
        second, b = self.stream([frame])
        self.assertEqual((first, second), (0, 0))
        p, q = a[0]["part"], b[0]["part"]
        self.assertNotEqual(p, q)
        roster = StringIO(f"part,line,lot\n{p},A,L1\n{q},A,L1\n")
        check = reconcile(self.db, roster)
        self.assertEqual(check["status"], "INVESTIGATE")
        self.assertEqual(check["repeated_bytes"], [[p, q]])
        self.assertEqual(verify(self.db)["scored"], 2)

    def test_conflicting_frame_stale_timestamp_and_missing_capture(self):
        frames = [
            Frame(self.image, "12", 10, "camera", {}),
            Frame(self.image, "12", 11, "camera", {}),
            Frame(self.image, "14", 8, "camera", {}),
            CameraError("no frame"),
        ]
        code, rows = self.stream(frames, run_id="line1")
        self.assertEqual(code, 1)
        self.assertEqual(
            [r["decision"] for r in rows], ["CLEAR", "ERROR", "ERROR", "ERROR"]
        )
        self.assertEqual(verify(self.db)["errors"], 3)
        check = reconcile(
            self.db, StringIO("part,line,lot\nline1-00000001,B,L1\nabsent,A,L1\n")
        )
        self.assertEqual(check["misrouted"], ["line1-00000001"])
        self.assertEqual(check["missing"], ["absent"])
        self.assertEqual(len(check["unexpected"]), 3)
        self.assertEqual(len(check["errors"]), 3)

    def test_clean_manifest_and_damaged_evidence(self):
        self.stream([Frame(self.image, "1", 10, "camera", {})], run_id="demo")
        roster = "part,line,lot\ndemo-00000001,A,L1\n"
        self.assertEqual(reconcile(self.db, StringIO(roster))["status"], "MATCH")
        with self.db:
            self.db.execute("UPDATE events SET original=x'00'")
        self.assertEqual(
            reconcile(self.db, StringIO(roster))["damaged"], ["demo-00000001"]
        )
        for bad in ["part,line,lot\n", roster + "demo-00000001,A,L1\n"]:
            with self.assertRaises(ValueError):
                reconcile(self.db, StringIO(bad))


class BufferTests(unittest.TestCase):
    def test_returned_frame_survives_buffer_reuse(self):
        camera = GenICamCamera()
        data = np.arange(100, dtype=np.uint8)
        component = SimpleNamespace(data=data, width=10, height=10, data_format="Mono8")
        buffer = Mock()
        buffer.payload.components = [component]

        class Lease:
            def __enter__(self):
                return buffer

            def __exit__(self, *args):
                data.fill(0)

        camera._camera = Mock()
        camera._camera.fetch.return_value = Lease()
        frame = camera.grab()
        self.assertEqual(frame.image[9, 9], 99)

    def test_mono_and_release_on_error(self):
        camera = PylonCamera()
        camera._camera = Mock()
        camera._camera.PixelFormat.GetValue.return_value = "Mono8"
        grab = camera._camera.RetrieveResult.return_value
        grab.Array = np.arange(100, dtype=np.uint8).reshape(10, 10)
        grab.GrabSucceeded.return_value = True
        frame = camera.grab()
        grab.Release.assert_called_once()
        np.testing.assert_equal(frame.image, grab.Array)
        grab.Array.fill(0)
        self.assertEqual(frame.image[9, 9], 99)
        grab.GrabSucceeded.return_value = False
        with self.assertRaises(CameraError):
            camera.grab()
        self.assertEqual(grab.Release.call_count, 2)

    def test_reject_packed_or_mislabeled_data(self):
        for name in ("Mono12p", "Mono16", "unknown", "BayerRG10Packed"):
            with self.assertRaises(CameraError):
                genicam_to_gray(np.zeros((16, 16), np.uint8), name)
