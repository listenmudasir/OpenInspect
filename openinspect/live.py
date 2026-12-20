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
import re
import sqlite3

from .camera import CameraError, CameraSession, create_camera
from .ledger import Station, connect, field


def run_stream(
    db_path: Path,
    root: Path,
    adapter: str,
    identifier: str,
    frames: int,
    settings: dict,
    fps: float,
    timeout: float,
    line: str,
    lot: str,
    run_id: str | None = None,
) -> int:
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
    line, lot = field(line), field(lot)
    if run_id is None:
        run_id = secrets.token_hex(12)
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", run_id):
        raise ValueError("Run ID must use 1–48 letters, digits, hyphens or underscores")
    if adapter == "directory" and Path(identifier).resolve() == root.resolve():
        raise ValueError("Keep camera input and captured evidence separate")
    # A missing frame cannot be replaced by a later trigger during a retry.
    camera = CameraSession(
        lambda: create_camera(adapter, identifier, settings, fps=fps), max_retries=1
    )
    try:
        with closing(connect(db_path)) as db:
            station = Station(db, root)
            if getattr(station, "recipe", {}).get("paired"):
                raise ValueError("Use manifest ingestion for paired reference recipes")
            station.timeout = min(station.timeout, timeout * 1000)
            failed = False
            seen = set()
            last_stamp = None
            for index in range(1, frames + 1):
                part = f"{run_id}-{index:08}"
                name = f"{adapter}-{part}.png"
                event = dict(
                    part=part,
                    line=line,
                    lot=lot,
                    image=name,
                    capture=datetime.now(timezone.utc).isoformat(),
                )
                info = dict(run_id=run_id, attempt=index, adapter=adapter)
                started = time.perf_counter()
                failure = None
                try:
                    frame = camera.grab()
                    event["capture"] = datetime.now(timezone.utc).isoformat()
                    # Never include network credentials in JSON, filenames or the ledger.
                    frame_id = str(frame.frame_id)
                    for secret in (identifier, frame.camera):
                        if secret and (
                            "://" in secret or adapter in {"network", "ip", "rtsp"}
                        ):
                            frame_id = frame_id.replace(secret, "stream")
                    info.update(
                        frame_id=frame_id, host_monotonic_ns=int(frame.timestamp_ns)
                    )
                    if frame_id in seen or (
                        last_stamp is not None and frame.timestamp_ns <= last_stamp
                    ):
                        raise CameraError("Duplicate frame ID or stale timestamp")
                    seen.add(frame_id)
                    last_stamp = frame.timestamp_ns
                    if not frame.image.size or frame.image.dtype.name != "uint8":
                        raise CameraError("Invalid capture format")
                    ok, png = cv2.imencode(".png", frame.image)
                    if not ok:
                        raise CameraError("Failed to encode frame")
                    with (root / name).open("xb") as file:
                        file.write(png.tobytes())
                except (CameraError, OSError, ValueError, cv2.error) as exc:
                    failure = (
                        str(exc)
                        if adapter not in {"network", "ip", "rtsp", "uvc"}
                        else "Camera acquisition failed"
                    )
                try:
                    record = station.process(
                        event,
                        acquired_at=started,
                        camera_info=info,
                        capture_error=failure,
                    )
                except (ValueError, sqlite3.Error, OSError) as exc:
                    print(
                        json.dumps(
                            dict(
                                part=part,
                                decision="ERROR",
                                unrecorded=True,
                                error=str(exc),
                            )
                        ),
                        flush=True,
                    )
                    return 1
                failed |= record["decision"] == "ERROR"
                # Emit the committed verdict. Delivery latency is a separate observation.
                print(
                    json.dumps(
                        dict(
                            record,
                            frame=info.get("frame_id"),
                            camera=adapter,
                            elapsed_ms=round((time.perf_counter() - started) * 1000, 3),
                        ),
                        allow_nan=False,
                    ),
                    flush=True,
                )
            return int(failed)
    finally:
        camera.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)

    sub.add_parser("discover")

    run = sub.add_parser("run")
    run.add_argument("--db", required=True, type=Path)
    run.add_argument("--root", required=True, type=Path)
    run.add_argument(
        "--adapter",
        required=True,
        choices=(
            "uvc",
            "rtsp",
            "ip",
            "network",
            "directory",
            "simulated",
            "basler",
            "genicam",
        ),
    )
    run.add_argument("--camera", default="")
    run.add_argument("--frames", type=int, default=100)
    run.add_argument("--fps", type=float, default=10)
    run.add_argument("--timeout", type=float, default=1.0)
    run.add_argument("--line", default="A")
    run.add_argument("--run-id", help="Unique prefix for reconciling attempts")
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
        name: value
        for name, value in (
            ("exposure", args.exposure),
            ("gain", args.gain),
            ("width", args.width),
            ("height", args.height),
            ("trigger_mode", args.trigger_mode),
            ("trigger_source", args.trigger_source),
            ("pixel_format", args.pixel_format),
        )
        if value is not None
    }
    if args.cti_files:
        settings["cti_files"] = args.cti_files
    return run_stream(
        args.db,
        args.root,
        args.adapter,
        args.camera,
        args.frames,
        settings,
        args.fps,
        args.timeout,
        args.line,
        args.lot,
        args.run_id,
    )


if __name__ == "__main__":
    raise SystemExit(main())
