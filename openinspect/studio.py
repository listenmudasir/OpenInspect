"""Single-run loopback workbench. No filesystem or upload endpoints."""

import argparse
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
from secrets import token_urlsafe
import threading
import webbrowser

import cv2

from .runtime import read
from .data import dataset
from .search import run


def serve(root, out, launch=True):
    if out.exists() or out.resolve().is_relative_to(root.resolve()):
        raise ValueError("Choose a fresh output directory outside the dataset")
    splits, config, _ = dataset(root)
    sample = read(splits["fit"][0].path)
    preview = base64.b64encode(cv2.imencode(".jpg", sample)[1]).decode()
    setup = dict(
        **config,
        name=root.name,
        sample=preview,
        counts={s: len(rows) for s, rows in splits.items()},
    )
    html = Path(__file__).with_name("setup.html").read_text(encoding="utf-8")
    html = html.replace("/*SETUP*/", json.dumps(setup).replace("<", r"\u003c"))
    lock = threading.Lock()
    prefix = "/" + token_urlsafe(24) + "/"
    allowed = {
        "index.html": "text/html; charset=utf-8",
        "runner.zip": "application/zip",
        "test.csv": "text/csv",
        "validation.csv": "text/csv",
        "results.json": "application/json",
    }

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, body, kind="text/html; charset=utf-8", status=200):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") != host or not self.path.startswith(prefix):
                return self.send_error(404)
            item = self.path[len(prefix) :]
            if not item:
                return self.send(html.encode())
            if item in allowed and (out / item).is_file():
                return self.send((out / item).read_bytes(), allowed[item])
            self.send_error(404)

        def do_POST(self):
            if (
                self.path != prefix + "run"
                or self.headers.get("Host") != host
                or self.headers.get("Origin") != "http://" + host
                or self.headers.get("Content-Type") != "application/json"
            ):
                return self.send_error(403)
            if not lock.acquire(blocking=False):
                return self.send_error(409)
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 2048:
                    raise ValueError("Invalid request size")
                data = json.loads(self.rfile.read(size))
                roi = [int(i) for i in data["roi"]]
                limits = {
                    k: float(data[k]) for k in ("min_recall", "max_false", "max_ms")
                }
                run(root, out, limits, roi, data.get("binary_cutoff", 127))
                self.send(b"OK", "text/plain")
            except (OSError, ValueError, KeyError, TypeError, cv2.error) as e:
                self.send(str(e).encode(), "text/plain; charset=utf-8", 400)
            finally:
                lock.release()

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as httpd:
        host = f"127.0.0.1:{httpd.server_port}"
        url = "http://" + host + prefix
        print(url, flush=True)
        if launch:
            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        serve(args.dataset, args.out, not args.no_browser)
    except (ValueError, OSError, KeyError, cv2.error) as error:
        parser.error(str(error))
