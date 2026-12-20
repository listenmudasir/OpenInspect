import json
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from openinspect.camera import (
    CameraError,
    CameraSession,
    DirectoryCamera,
    EndOfStream,
    Frame,
    SimulatedCamera,
    genicam_to_gray,
    open_camera,
)
from openinspect.live import run_stream


class CameraTests(unittest.TestCase):
    def test_simulated_camera_frame(self):
        camera = open_camera("simulated", "test", fps=1000)
        try:
            frame = camera.grab()
            self.assertEqual(frame.image.shape, (240, 320))
            self.assertEqual(frame.image.dtype, np.uint8)
            self.assertEqual(frame.metadata["adapter"], "simulated")
        finally:
            camera.close()

    def test_directory_camera(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            import cv2
            cv2.imwrite(str(root / "a.png"), np.full((20, 30), 100, np.uint8))
            cv2.imwrite(str(root / "b.png"), np.full((20, 30), 120, np.uint8))
            camera = DirectoryCamera(str(root), fps=1000)
            camera.open()
            self.assertEqual(camera.grab().frame_id, "1")
            self.assertEqual(camera.grab().frame_id, "2")
            with self.assertRaisesRegex(CameraError, "End"):
                camera.grab()

    def test_unknown_adapter(self):
        with self.assertRaisesRegex(CameraError, "Unknown camera adapter"):
            open_camera("unsupported")

    def test_camera_session_reconnects(self):
        class FlakyCamera:
            adapter = "test"

            def __init__(self):
                self.failures = 0
                self.opened = False

            def open(self):
                self.opened = True

            def close(self):
                self.opened = False

            def reconnect(self):
                self.opened = True

            def grab(self):
                self.failures += 1
                if self.failures == 1:
                    raise CameraError("temporary frame loss")
                import time
                return type("Frame", (), {
                    "image": np.zeros((2, 2), np.uint8),
                    "frame_id": "2",
                    "timestamp_ns": time.monotonic_ns(),
                    "camera": "test",
                    "metadata": {},
                })()

        class CameraFactory:
            def __call__(self):
                return FlakyCamera()

        session = CameraSession(CameraFactory(), max_retries=2, reconnect_delay=0)
        frame = session.grab()
        self.assertEqual(frame.frame_id, "2")
        session.close()

    def test_camera_session_does_not_replay_directory_after_eof(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cv2.imwrite(str(root / "only.png"), np.full((20, 30), 100, np.uint8))
            session = CameraSession(
                lambda: DirectoryCamera(str(root), fps=1000),
                max_retries=3,
                reconnect_delay=0,
            )
            try:
                self.assertEqual(session.grab().frame_id, "1")
                with self.assertRaises(EndOfStream):
                    session.grab()
            finally:
                session.close()

    def test_camera_session_retries_initial_open(self):
        class IntermittentCamera:
            attempts = 0

            def open(self):
                type(self).attempts += 1
                if type(self).attempts == 1:
                    raise CameraError("temporary startup failure")

            def close(self):
                pass

            def grab(self):
                return Frame(np.zeros((2, 2), np.uint8), "1", 1, "test", {})

        session = CameraSession(
            IntermittentCamera, max_retries=2, reconnect_delay=0
        )
        try:
            self.assertEqual(IntermittentCamera.attempts, 2)
            self.assertEqual(session.grab().frame_id, "1")
        finally:
            session.close()

    def test_genicam_pixel_conversion_uses_format_bit_depth(self):
        raw = np.array([[0, 2048, 4095]], dtype=np.uint16)
        converted = genicam_to_gray(raw, "Mono12")
        np.testing.assert_array_equal(converted, [[0, 128, 255]])
        self.assertEqual(converted.dtype, np.uint8)

    def test_live_station_error_returns_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            db_path = root / "station.db"
            db_path.touch()

            class FakeDB:
                def close(self):
                    pass

            class FakeCamera:
                def grab(self):
                    return Frame(
                        np.full((20, 30), 100, np.uint8),
                        "cam:1",
                        1,
                        "cam",
                        {},
                    )

                def close(self):
                    pass

            class FakeStation:
                timeout = 0

                def __init__(self, _db, _root):
                    pass

                def process(self, _event, **_capture_context):
                    return {"decision": "ERROR", "error": "bad frame"}

            output = StringIO()
            with (
                patch("openinspect.live.CameraSession", return_value=FakeCamera()),
                patch("openinspect.live.connect", return_value=FakeDB()),
                patch("openinspect.live.Station", FakeStation),
                redirect_stdout(output),
            ):
                code = run_stream(
                    db_path, root, "simulated", "", 1, {}, 10, 1, "line", "lot"
                )
            self.assertEqual(code, 1)
            self.assertIn('"decision": "ERROR"', output.getvalue())
            self.assertIn("bad frame", output.getvalue())
