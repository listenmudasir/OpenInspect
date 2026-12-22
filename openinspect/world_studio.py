"""Single operator, loopback-only visual ranking without storing any captures."""

import base64
import json
from secrets import token_urlsafe
from urllib.parse import unquote
import webbrowser
import cv2

from .foundation import Frozen
from .teach import decode, fingerprint
from .workbench import loopback
from .world_rank import respond
from .world_data import digest


class Ranking:
    def __init__(self, device, download, factory=Frozen):
        self.factory = factory
        self.device = device
        self.download = download
        self.mode = None
        self.session = None
        self.frames = []

    def request(self, action, raw, headers):
        if action == "start":
            self.session = token_urlsafe(16)
            self.ready = False
            self.frames = []
            self.seen = set()
            self.refs = []
            return dict(session=self.session)
        if not self.session or self.session != headers.get("X-Session"):
            raise ValueError("Batch expired. Start another batch.")
        if action == "reference" and not self.ready:
            if len(self.frames) >= 8:
                raise ValueError("Limit of eight normal references")
            im = decode(raw)
            if sum(frame.nbytes for frame in self.frames) + im.nbytes > 384 * 1024**2:
                raise ValueError("Use smaller reference images")
            key = fingerprint(im)
            if key in self.seen:
                raise ValueError("Repeated reference")
            self.frames.append(im)
            self.refs.append(digest(raw))
            self.seen.add(key)
            return dict(count=len(self.frames))
        if action == "prepare" and not self.ready:
            spec = json.loads(raw)
            mode = spec["mode"]
            if mode not in ("vision", "text", "both") or bool(self.frames) != (
                mode != "text"
            ):
                raise ValueError("Incorrect references for selected mode")
            if mode != self.mode:
                self.mode = None
                self.engine = None
                self.engine = self.factory(
                    self.device, mode != "text", mode != "vision", self.download
                )
                self.mode = mode
            self.engine.prepare(self.frames, spec["normal"], spec["defect"])
            self.frames = []
            self.ready = True
            return dict(backend=self.engine.info, reference_hashes=self.refs)
        if action != "score" or not self.ready:
            raise ValueError("No active model")
        name = unquote(headers["X-Name"])[:200]
        row = dict(image=name, sha256=digest(raw))
        try:
            im = decode(raw)
            key = fingerprint(im)
            if key in self.seen:
                raise ValueError("Duplicate or reference capture")
            self.seen.add(key)
            scores, peak, view, _ = respond(
                self.engine, im, "text" if self.mode == "text" else "bank"
            )
            scale = min(1.0, 960 / max(view.shape[:2]))
            ok, image = cv2.imencode(
                ".jpg",
                cv2.resize(
                    view, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA
                ),
            )
            if not ok:
                raise ValueError("Overlay encoding failed")
            row.update(
                status="RANKED",
                scores=scores,
                peak=peak,
                score=scores["text" if self.mode == "text" else "bank"],
            )
            return dict(
                record=row,
                overlay="data:image/jpeg;base64," + base64.b64encode(image).decode(),
            )
        except (ValueError, cv2.error, RuntimeError) as e:
            row.update(status="ERROR", error=str(e))
            return dict(record=row)


def serve(device, download, no_browser):
    server, url = loopback(Ranking(device, download), "world.html")
    with server:
        print(url, flush=True)
        if not no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
