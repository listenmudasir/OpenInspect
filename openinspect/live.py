"""Synchronous file-backed live capture runner.

The live runner uses the hardware-neutral camera adapters and writes evidence
plus JSONL status to a local station. It does not emit PLC or actuator
signals. The timeout is a post-operation check and cannot interrupt a blocked
vendor SDK call.
"""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import argparse
import json
from pathlib import Path
import secrets
import time
import math

import cv2
import numpy as np

from .camera import CameraError, CameraSession, create_camera
from .ledger import Station, connect, initialize


def run_stream(db_path: Path, root: Path, adapter: str, identifier: str,
               frames: int, settings: dict, fps: float, timeout: float,
               line: str, lot: str) -> int:
    if frames < 1:
        raise ValueError("frames must be a positive integer")
    if not math.isfinite(fps) or fps <= 0:
        raise ValueError("fps must be finite and positive")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("timeout must be finite and positive")
    if not root.is_dir():
        raise ValueError("Capture root must be an existing directory")
    if not db_path.is_file():
        raise ValueError("Station database does not exist")
    camera = CameraSession(
        lambda: create_camera(adapter, identifier, settings, fps=fps)
    )
    try:
        with closing(connect(db_path)) as db:
            station = Station(db, root)
            station.timeout = timeout * 1000
            failures = 0
            run_id = secrets.token_hex(6)
            for index in range(frames):
                started = time.monotonic()
                try:
                    frame = camera.grab()
                    camera_name = Path(identifier).name or adapter
                    name = f"{camera_name}-{run_id}-{index + 1:08}.png"
                    if not cv2.imwrite(str(root / name), frame.image):
                        raise CameraError(f"Cannot save frame {frame.frame_id}")
                    event = {
                        "part": f"{lot}-{index + 1:08}",
                        "capture": datetime.now(timezone.utc).isoformat(),
                        "line": line,
                        "lot": lot,
                        "image": name,
                    }
                    record = station.process(event)
                    decision = record["decision"]
                    if decision == "ERROR":
                        failures += 1
                except (CameraError, OSError, ValueError, cv2.error) as exc:
                    failures += 1
                    print(json.dumps({
                        "decision": "ERROR",
                        "frame": index + 1,
                        "error": str(exc),
                    }, allow_nan=False), flush=True)
                    continue
                elapsed = time.monotonic() - started
                if elapsed >= timeout:
                    decision = "ERROR"
                    failures += 1
                    print(json.dumps({
                        "decision": decision,
                        "frame": frame.frame_id,
                        "error": "Acquisition and inspection timeout",
                    }, allow_nan=False), flush=True)
                else:
                    print(json.dumps({
                        "frame": frame.frame_id,
                        "camera": frame.camera,
                        "decision": decision,
                        "error": record.get("error"),
                        "processing_ms": record.get("processing_ms"),
                        "elapsed_ms": round(elapsed * 1000, 3),
                    }, allow_nan=False), flush=True)
                    if decision == "ERROR":
                        continue
            return 1 if failures else 0
    finally:
        camera.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)

    discover = sub.add_parser("discover")

    run = sub.add_parser("run")
    run.add_argument("--db", required=True, type=Path)
    run.add_argument("--root", required=True, type=Path)
    run.add_argument("--adapter", required=True,
                     choices=("uvc", "rtsp", "ip", "network", "directory",
                              "simulated", "basler", "genicam"))
    run.add_argument("--camera", default="")
    run.add_argument("--frames", type=int, default=100)
    run.add_argument("--fps", type=float, default=10)
    run.add_argument("--timeout", type=float, default=1.0)
    run.add_argument("--line", default="A")
    run.add_argument("--lot", default="LIVE")
    run.add_argument("--exposure", type=float)
    run.add_argument("--gain", type=float)
    run.add_argument("--width", type=int)
    run.add_argument("--height", type=int)
    run.add_argument(
        "--genicam-cti",
        action="append",
        dest="cti_files",
        help="GenTL producer .cti file or directory; repeat as needed",
    )
    run.add_argument("--trigger-mode")
    run.add_argument("--trigger-source")
    run.add_argument("--pixel-format")

    args = parser.parse_args()
    if args.action == "discover":
        from .camera import discover
        print(json.dumps([vars(item) for item in discover()], indent=2))
        return 0

    settings = {
        name: value for name, value in (
            ("exposure", args.exposure),
            ("gain", args.gain),
            ("width", args.width),
            ("height", args.height),
            ("trigger_mode", args.trigger_mode),
            ("trigger_source", args.trigger_source),
            ("pixel_format", args.pixel_format),
        ) if value is not None
    }
    if args.cti_files:
        settings["cti_files"] = args.cti_files
    return run_stream(
        args.db, args.root, args.adapter, args.camera, args.frames,
        settings, args.fps, args.timeout, args.line, args.lot,
    )


if __name__ == "__main__":
    raise SystemExit(main())
