"""Loopback-only teaching station for trusted local captures. No disposition output."""

import argparse
import base64
import csv
from datetime import datetime, timezone
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
import json
from pathlib import Path
import re
from secrets import token_urlsafe
from threading import Lock
from time import perf_counter
from urllib.parse import unquote
import webbrowser

import cv2
import numpy as np

from .camera import CameraError, open_camera
from .teach import VERSION, calibrate, decode, evaluate, fit, overlay

LIMIT = 24 * 1024**2


def png(image):
    ok, packed = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("Cannot encode frame")
    return packed.tobytes()


def preview(image):
    return "data:image/png;base64," + base64.b64encode(png(image)).decode()


def save_model(model, folder, name):
    meta = {k: v for k, v in model.items() if k not in ("stats", "reference", "seen")}
    meta.update(
        version=VERSION,
        name=name,
        seen=sorted(model["seen"]),
        opencv=cv2.__version__,
        numpy=np.__version__,
    )
    arrays = dict(
        reference=model["reference"],
        metadata=np.array(json.dumps(meta, allow_nan=False)),
    )
    for side, mean, std in model["stats"]:
        arrays[f"mean{side}"] = mean
        arrays[f"std{side}"] = std
    buf = BytesIO()
    np.savez(buf, **arrays)
    raw = buf.getvalue()
    key = sha256(raw).hexdigest()
    path = folder / (key + ".npz")
    if not path.exists():
        with path.open("xb") as f:
            f.write(raw)
    return key


def load_model(folder, key):
    if not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Invalid model ID")
    raw = (folder / (key + ".npz")).read_bytes()
    if sha256(raw).hexdigest() != key:
        raise ValueError("Model checksum mismatch")
    with np.load(BytesIO(raw), allow_pickle=False) as z:
        model = json.loads(str(z["metadata"]))
        if model["version"] != VERSION:
            raise ValueError("Wrong model version")
        model.update(
            shape=tuple(model["shape"]),
            seen=set(model["seen"]),
            reference=z["reference"],
            stats=[(s, z[f"mean{s}"], z[f"std{s}"]) for s in (3, 9, 21)],
        )
    return model


class Station:
    def __init__(self, root, camera=None):
        self.root = root
        self.camera = camera
        self.examples = Path("examples/pcb1")
        self.models = root / "models"
        self.models.mkdir(parents=True, exist_ok=True)
        self.key = None
        self.pending = []
        self.batch = None
        self.last_stamp = None

    def models_list(self):
        items = []
        for p in sorted(
            self.models.glob("*.npz"), key=lambda f: f.stat().st_mtime, reverse=True
        ):
            if not re.fullmatch("[a-f0-9]{64}", p.stem):
                continue
            try:
                with np.load(p, allow_pickle=False) as data:
                    name = json.loads(str(data["metadata"]))["name"]
                items.append(dict(id=p.stem, name=name))
            except (OSError, ValueError, KeyError, TypeError):
                continue
        return dict(
            models=items,
            camera=self.camera.adapter if self.camera else None,
            example=(self.examples / "manifest.csv").is_file(),
        )

    def example(self):
        with (self.examples / "manifest.csv").open(encoding="utf8") as f:
            rows = list(csv.DictReader(f))
        parts = {"teach": [], "calibrate": [], "inspect": []}
        for row in rows:
            if not re.fullmatch(
                r"(teach|calibrate|inspect)/[0-9a-f]{12}\.jpg", row["path"]
            ):
                raise ValueError("Unexpected sample filename")
            folder, name = row["path"].split("/")
            raw = (self.examples / row["path"]).read_bytes()
            if sha256(raw).hexdigest() != row["sha256"]:
                raise ValueError("Sample digest mismatch")
            parts[folder].append((name, raw))
        if list(map(len, parts.values())) != [8, 19, 8]:
            raise ValueError("Incomplete sample set")
        model = fit([decode(raw) for _, raw in parts["teach"]])
        calibrate(model, (decode(raw) for _, raw in parts["calibrate"]))
        active = self.activate(save_model(model, self.models, "VisA · PCB1 · example"))
        results = [self.inspect(raw, name, self.key) for name, raw in parts["inspect"]]
        return dict(model=active, results=results)

    def activate(self, key):
        model = load_model(self.models, key)
        self.key, self.model = key, model
        self.batch = None
        return dict(
            id=key,
            reference=preview(model["reference"]),
            rect=model["rect"],
            name=model["name"],
            cutoff=model["thresholds"]["multiscale"],
            alpha=model["alpha"],
            cal=len(model["calibration"]),
            fit=len(model["seen"]) - len(model["calibration"]),
        )

    def train(self, options):
        name = options["name"].strip()
        if not 0 < len(name) <= 72:
            raise ValueError("Provide a short model name")
        count = int(options["count"])
        if len(self.pending) != int(options["total"]) or not 3 <= count <= 64:
            raise ValueError("Incomplete training batch")
        try:
            model = fit(self.pending[:count], options.get("rect"))
            calibrate(model, self.pending[count:], float(options["alpha"]))
            return self.activate(save_model(model, self.models, name))
        finally:
            self.pending.clear()

    def capture(self):
        if not self.camera:
            raise ValueError("Camera input disabled")
        frame = self.camera.grab()
        if self.last_stamp is not None and frame.timestamp_ns <= self.last_stamp:
            raise ValueError("Stale camera frame")
        self.last_stamp = frame.timestamp_ns
        return png(frame.image), dict(
            adapter=self.camera.adapter,
            frame=str(frame.frame_id),
            timestamp_ns=int(frame.timestamp_ns),
        )

    def inspect(self, raw, name, key, capture=False):
        if not self.key or self.key != key:
            raise ValueError("Reload the selected model")
        if self.batch is None:
            self.batch = self.root / "batches" / token_urlsafe(12)
            self.batch.mkdir(parents=True)
        stamp = datetime.now(timezone.utc).isoformat()
        stem = token_urlsafe(12)
        row = dict(
            source=name,
            model=key,
            utc=stamp,
            evidence=stem,
            batch=self.batch.name,
            status="ERROR",
        )
        extra = {}
        try:
            if capture:
                raw, row["camera"] = self.capture()
                (self.batch / (stem + "-source.png")).write_bytes(raw)
            row["sha256"] = sha256(raw).hexdigest()
            start = perf_counter()
            answers, im, responses, q, matrix = evaluate(self.model, decode(raw))
            ms = (perf_counter() - start) * 1000
            view = overlay(self.model, im, responses, answers)
            (self.batch / (stem + ".png")).write_bytes(png(view))
            extra = dict(view=preview(view), aligned=preview(im))
            row.update(
                answers["multiscale"],
                methods=answers,
                alignment=q,
                matrix=matrix.tolist(),
                decode_score_ms=ms,
            )
        except (OSError, ValueError, CameraError, cv2.error) as exc:
            row.update(status="ERROR", error=str(exc))
        with (self.batch / "records.jsonl").open("a", encoding="utf8") as stream:
            stream.write(json.dumps(row, allow_nan=False) + "\n")
        return dict(record=row, **extra)

    def request(self, action, raw, headers):
        if action == "state":
            return self.models_list()
        if action == "example":
            return self.example()
        if action == "reset":
            self.pending.clear()
            self.key = None
            return {}
        if action == "stage":
            if len(self.pending) >= 264:
                raise ValueError("Too many teaching images")
            im = decode(raw)
            if sum(a.nbytes for a in self.pending) + im.nbytes > 768 * 1024**2:
                raise ValueError("Teaching set exceeds 768 MiB decoded")
            self.pending.append(im)
            return dict(count=len(self.pending))
        if action == "train":
            return self.train(json.loads(raw))
        if action == "load":
            return self.activate(json.loads(raw)["id"])
        if action in ("inspect", "camera"):
            return self.inspect(
                raw,
                unquote(headers["X-Name"])[:200],
                headers["X-Model"],
                action == "camera",
            )
        raise ValueError("Unknown action")


def server(root, camera=None):
    site = Station(root, camera)
    lock = Lock()
    prefix = "/" + token_urlsafe(24) + "/"
    html = Path(__file__).with_name("teach.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def respond(self, data, status=200):
            body = html if data is None else json.dumps(data, allow_nan=False).encode()
            self.send_response(status)
            self.send_header(
                "Content-Type",
                ("text/html" if data is None else "application/json")
                + "; charset=utf-8",
            )
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; img-src data: blob:; connect-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") != host or self.path != prefix:
                return self.send_error(404)
            self.respond(None)

        def do_POST(self):
            if (
                self.headers.get("Host") != host
                or self.headers.get("Origin") != "http://" + host
                or not self.path.startswith(prefix)
                or self.headers.get("Content-Type") != "application/octet-stream"
            ):
                return self.send_error(403)
            if not lock.acquire(False):
                return self.respond(dict(error="Station busy"), 409)
            try:
                size = int(self.headers.get("Content-Length", -1))
                if not 0 <= size <= LIMIT:
                    raise ValueError("Maximum file size is 24 MiB")
                self.connection.settimeout(30)
                raw = self.rfile.read(size)
                if len(raw) != size:
                    raise ValueError("Incomplete upload")
                result = site.request(self.path[len(prefix) :], raw, self.headers)
                self.respond(result)
            except (OSError, TypeError, KeyError, ValueError, cv2.error) as e:
                self.respond(dict(error=str(e)), 400)
            finally:
                lock.release()

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    host = f"127.0.0.1:{httpd.server_port}"
    return httpd, "http://" + host + prefix


def main(argv):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--workspace", type=Path, default=Path("runs/teach"))
    cli.add_argument("--no-browser", action="store_true")
    cli.add_argument("--adapter", choices=["uvc", "basler", "genicam", "directory"])
    cli.add_argument("--camera", default="")
    cli.add_argument("--settings", type=Path)
    args = cli.parse_args(argv)
    cv2.setNumThreads(1)
    camera = None
    try:
        if args.adapter:
            settings = json.loads(args.settings.read_text()) if args.settings else {}
            camera = open_camera(args.adapter, args.camera, settings, fps=30)
        httpd, url = server(args.workspace, camera)
        with httpd:
            print(url, flush=True)
            if not args.no_browser:
                webbrowser.open(url)
            httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    except (ValueError, OSError, CameraError) as e:
        cli.error(str(e))
    finally:
        if camera:
            camera.close()
    return 0
