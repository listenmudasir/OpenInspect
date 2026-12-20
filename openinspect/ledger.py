"""One immutable recipe per local shadow-inspection database."""

from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import sqlite3
from time import perf_counter
from zipfile import ZipFile

import cv2
import numpy as np

from . import runtime
from .discovery import closest, descriptor

SCHEMA = """
CREATE TABLE station(id INTEGER PRIMARY KEY CHECK(id=1), archive BLOB NOT NULL, digest TEXT NOT NULL,
 approved_by TEXT NOT NULL, approved_at TEXT NOT NULL, cutoff REAL NOT NULL, timeout REAL NOT NULL);
CREATE TABLE patterns(id INTEGER PRIMARY KEY, vector BLOB NOT NULL);
CREATE TABLE events(seq INTEGER PRIMARY KEY, part TEXT UNIQUE NOT NULL, request TEXT NOT NULL,
 capture TEXT NOT NULL, line TEXT NOT NULL, lot TEXT NOT NULL, recorded TEXT NOT NULL,
 digest TEXT NOT NULL, result TEXT NOT NULL, pattern INTEGER REFERENCES patterns(id),
 preview BLOB, original BLOB, template BLOB);
CREATE TABLE reviews(id INTEGER PRIMARY KEY, seq INTEGER REFERENCES events(seq),
 revision INTEGER NOT NULL, reviewer TEXT NOT NULL, label TEXT NOT NULL, note TEXT NOT NULL,
 recorded TEXT NOT NULL, UNIQUE(seq,revision));
CREATE INDEX by_time ON events(capture,seq);
CREATE INDEX by_line ON events(line,capture);
CREATE INDEX by_pattern ON events(pattern);
PRAGMA user_version=1;
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def field(value, limit=100):
    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > limit
        or not value.isprintable()
    ):
        raise ValueError("Invalid or empty text field")
    return value.strip()


def connect(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=rw", uri=True, timeout=15)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA synchronous=FULL")
    if db.execute("PRAGMA user_version").fetchone()[0] != 1:
        db.close()
        raise ValueError("Unknown station schema")
    return db


def check_qualification(recipe):
    from .search import (
        clopper_pearson_lower,
        clopper_pearson_upper,
        QUALIFICATION_CONFIDENCE,
    )

    evidence = recipe.get("test_counts")
    if (
        not isinstance(evidence, dict)
        or recipe.get("qualification", {}).get("confidence") != QUALIFICATION_CONFIDENCE
    ):
        raise ValueError(
            "Missing current qualification evidence. Re-evaluate in a fresh study."
        )
    tp, fn, fp, tn = (evidence.get(k) for k in ("tp", "fn", "fp", "tn"))
    if any(type(v) is not int or v < 0 for v in (tp, fn, fp, tn)):
        raise ValueError("Invalid qualification counts")
    limits = recipe["limits"]
    if not (
        0 < limits["min_recall"] <= 1
        and 0 <= limits["max_false"] < 1
        and 0 < limits["max_ms"] < float("inf")
    ):
        raise ValueError("Invalid qualification limits")
    if (
        clopper_pearson_lower(tp, tp + fn) < limits["min_recall"]
        or clopper_pearson_upper(fp, fp + tn) > limits["max_false"]
    ):
        raise ValueError("Test counts fail the recipe confidence gates")


def unpack(blob):
    with ZipFile(BytesIO(blob)) as z:
        if z.read("inspect_image.py").replace(b"\r\n", b"\n") != Path(
            runtime.__file__
        ).read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError("Runner version differs from installed runtime")
        raw = z.read("recipe.json")
        recipe = json.loads(raw)
        weights = z.read("parameters.npz")
    if (
        recipe["status"] != "QUALIFIED"
        or sha256(weights).hexdigest() != recipe["sha256"]
    ):
        raise ValueError("Unqualified recipe or checksum mismatch")
    check_qualification(recipe)
    if not math.isfinite(recipe["threshold"]) or recipe["threshold"] < 0:
        raise ValueError("Invalid threshold")
    with np.load(BytesIO(weights), allow_pickle=False) as arrays:
        model = dict(arrays)
    if recipe["method"] == "patchcore":
        runtime.load_encoder(model)
    elif recipe["method"] not in runtime.NAMES:
        raise ValueError("Unknown inspection method")
    return recipe, model, sha256(raw).hexdigest()[:16]


def initialize(path, archive, approved_by, cutoff=0.78, timeout=1000):
    actor = field(approved_by)
    if not 0 < cutoff <= 1 or not 0 < timeout < float("inf"):
        raise ValueError("Invalid similarity or timeout")
    blob = archive.read_bytes()
    recipe, _, identifier = unpack(blob)
    path.parent.mkdir(exist_ok=True, parents=True)
    path.touch(mode=0o600, exist_ok=False)
    db = sqlite3.connect(path)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
        with db:
            db.execute(
                "INSERT INTO station VALUES(1,?,?,?,?,?,?)",
                (blob, sha256(blob).hexdigest(), actor, now(), cutoff, timeout),
            )
    finally:
        db.close()
    return identifier


def validate(event, paired):
    keys = {"part", "capture", "line", "lot", "image"}
    if paired:
        keys.add("reference")
    if not isinstance(event, dict) or set(event) != keys:
        raise ValueError("Expected fields: " + ", ".join(sorted(keys)))
    record = {
        k: field(v, 512 if k in {"image", "reference"} else 100)
        for k, v in event.items()
    }
    stamp = datetime.fromisoformat(record["capture"].replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Capture time needs a UTC offset")
    record["capture"] = stamp.astimezone(timezone.utc).isoformat(
        timespec="microseconds"
    )
    return record


def contents(root, name):
    path = (root / name).resolve()
    if Path(name).is_absolute() or not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Missing or invalid capture path")
    if path.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("Frame exceeds 64 MiB")
    return path.read_bytes()


def decode(raw):
    frame = (
        cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
        if raw
        else None
    )
    if frame is None or frame.dtype != np.uint8:
        raise ValueError("Expected readable 8-bit frame")
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame


def thumbnail(frame, peak):
    w = min(frame.shape[1], 400)
    h = max(1, round(frame.shape[0] * w / frame.shape[1]))
    view = cv2.cvtColor(
        cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA), cv2.COLOR_GRAY2BGR
    )
    if peak:
        center = tuple(round(v * w / frame.shape[1]) for v in peak)
        cv2.circle(view, center, 13, (0, 175, 255), 2, cv2.LINE_AA)
    return cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 84])[1].tobytes()


class Station:
    def __init__(self, db, root):
        self.db = db
        self.root = root.resolve(strict=True)
        row = db.execute("SELECT * FROM station").fetchone()
        if row is None or sha256(row["archive"]).hexdigest() != row["digest"]:
            raise ValueError("Missing or modified station recipe")
        self.recipe, self.model, self.identifier = unpack(row["archive"])
        self.cutoff = row["cutoff"]
        self.timeout = row["timeout"]
        cv2.setNumThreads(1)

    def inspect(self, raw, ref):
        image = decode(raw)
        template = decode(ref) if ref is not None else None
        if template is not None and np.array_equal(template, image):
            raise ValueError("Paired reference duplicates capture")
        details = {}
        score, peak, heat = runtime.evaluate(
            self.recipe["method"], image, template, self.recipe, self.model, details
        )
        decision = runtime.decide(score, self.recipe["threshold"])
        crop, _ = runtime.register(image, self.recipe, self.model)
        x, y = self.recipe["roi"][:2]
        local = [peak[0] - x, peak[1] - y]
        review = decision == "REVIEW"
        return (
            dict(decision=decision, score=score, peak_xy=peak, **details),
            thumbnail(crop, local if review else None),
            descriptor(crop, local, heat) if review else None,
        )

    def process(self, event, *, acquired_at=None, camera_info=None, capture_error=None):
        record = validate(event, self.recipe["paired"])
        request = json.dumps(record, sort_keys=True)
        started = perf_counter() if acquired_at is None else acquired_at
        raw = ref = preview = vector = pattern = None
        try:
            if capture_error:
                raise ValueError(capture_error)
            raw = contents(self.root, record["image"])
            if self.recipe["paired"]:
                ref = contents(self.root, record["reference"])
            result, preview, vector = self.inspect(raw, ref)
        except (ValueError, KeyError, OSError, cv2.error) as exc:
            result = dict(decision="ERROR", error=str(exc))
        digest = sha256(raw).hexdigest() if raw is not None else ""
        refhash = sha256(ref).hexdigest() if ref is not None else ""
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            old = self.db.execute(
                "SELECT request,digest,result FROM events WHERE part=?",
                (record["part"],),
            ).fetchone()
            if old:
                prior = json.loads(old["result"])
                if (
                    old["request"] != request
                    or old["digest"] != digest
                    or prior["reference_sha256"] != refhash
                ):
                    raise ValueError("Part ID reused with different data")
                return dict(prior, replayed=True)
            if vector is not None:
                groups = self.db.execute(
                    "SELECT * FROM patterns ORDER BY id"
                ).fetchall()
                idx, similarity = closest(
                    vector,
                    [np.frombuffer(g["vector"], dtype="<f4") for g in groups],
                    self.cutoff,
                )
                result["similarity"] = similarity
                if idx is not None:
                    pattern = groups[idx]["id"]
            ms = (perf_counter() - started) * 1000
            if ms >= self.timeout and result["decision"] != "ERROR":
                result = dict(decision="ERROR", error="Inspection timeout")
                pattern = vector = None
            new_pattern = vector is not None and pattern is None
            if new_pattern:
                pattern = self.db.execute(
                    "INSERT INTO patterns(vector) VALUES(?)",
                    (vector.astype("<f4").tobytes(),),
                ).lastrowid
            if camera_info is not None:
                result["acquisition"] = camera_info
                result["timeout_ms"] = self.timeout
            result.update(
                part=record["part"],
                recipe_id=self.identifier,
                threshold=self.recipe["threshold"],
                pattern=pattern,
                reference_sha256=refhash,
                processing_ms=round(ms, 3),
            )
            self.db.execute(
                "INSERT INTO events(part,request,capture,line,lot,recorded,digest,result,pattern,preview,original,template) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    record["part"],
                    request,
                    record["capture"],
                    record["line"],
                    record["lot"],
                    now(),
                    digest,
                    json.dumps(result, allow_nan=False),
                    pattern,
                    preview,
                    raw,
                    ref,
                ),
            )
            # Account for a slow evidence insert before the transaction is visible.
            if acquired_at is not None and result["decision"] != "ERROR":
                elapsed = (perf_counter() - started) * 1000
                if elapsed >= self.timeout:
                    result = dict(
                        decision="ERROR",
                        error="Inspection timeout",
                        part=record["part"],
                        recipe_id=self.identifier,
                        threshold=self.recipe["threshold"],
                        pattern=None,
                        processing_ms=round(elapsed, 3),
                        reference_sha256=refhash,
                        acquisition=camera_info,
                        timeout_ms=self.timeout,
                    )
                    self.db.execute(
                        "UPDATE events SET pattern=NULL,preview=NULL,result=? WHERE part=?",
                        (json.dumps(result, allow_nan=False), record["part"]),
                    )
                    if new_pattern:
                        self.db.execute("DELETE FROM patterns WHERE id=?", (pattern,))
        return result


def review(db, seq, revision, reviewer, label, note):
    if (
        type(seq) is not int
        or type(revision) is not int
        or label not in ("good", "defect", "uncertain")
    ):
        raise ValueError("Invalid review")
    with db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT result FROM events WHERE seq=?", (seq,)).fetchone()
        if not row or json.loads(row["result"])["decision"] == "ERROR":
            raise ValueError("No valid inspection to review")
        current = db.execute(
            "SELECT count(*) FROM reviews WHERE seq=?", (seq,)
        ).fetchone()[0]
        if revision != current:
            raise ValueError("Stale review. Refresh before saving.")
        db.execute(
            "INSERT INTO reviews(seq,revision,reviewer,label,note,recorded) VALUES(?,?,?,?,?,?)",
            (seq, current + 1, field(reviewer), label, field(note, 400), now()),
        )


def verify(db):
    """Re-score retained frames and check detector, evidence and grouping consistency."""
    db.execute("BEGIN")
    try:
        if (
            db.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
            or db.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Database integrity check failed")
        station = Station(db, Path("."))
        counts = {"scored": 0, "errors": 0}
        representatives = []
        for row in db.execute("SELECT * FROM events ORDER BY seq"):
            event = validate(json.loads(row["request"]), station.recipe["paired"])
            result = json.loads(row["result"])
            if (
                any(row[k] != event[k] for k in ("capture", "part", "line", "lot"))
                or result["part"] != row["part"]
                or result["recipe_id"] != station.identifier
                or result["threshold"] != station.recipe["threshold"]
            ):
                raise ValueError(f"Metadata mismatch at {row['seq']}")
            for content, digest in (
                (row["original"], row["digest"]),
                (row["template"], result["reference_sha256"]),
            ):
                if (
                    sha256(content).hexdigest() if content is not None else ""
                ) != digest:
                    raise ValueError(f"Evidence changed at {row['seq']}")
            if result["decision"] == "ERROR":
                if row["pattern"] is not None or "score" in result:
                    raise ValueError("Invalid error record")
                counts["errors"] += 1
                continue
            actual, _, vector = station.inspect(row["original"], row["template"])
            if (
                actual["decision"] != result["decision"]
                or actual["peak_xy"] != result["peak_xy"]
                or not math.isclose(actual["score"], result["score"], abs_tol=1e-5)
            ):
                raise ValueError(f"Decision mismatch at {row['seq']}")
            pattern = None
            if vector is not None:
                idx, _ = closest(vector, representatives, station.cutoff)
                if idx is None:
                    idx = len(representatives)
                    representatives.append(vector)
                pattern = idx + 1
            if pattern != row["pattern"] or pattern != result["pattern"]:
                raise ValueError(f"Group mismatch at {row['seq']}")
            counts["scored"] += 1
        stored = db.execute("SELECT vector FROM patterns ORDER BY id").fetchall()
        if len(stored) != len(representatives) or any(
            not np.allclose(np.frombuffer(row[0], dtype="<f4"), vector, atol=1e-5)
            for row, vector in zip(stored, representatives)
        ):
            raise ValueError("Pattern evidence changed")
        return dict(**counts, patterns=len(stored), recipe_id=station.identifier)
    finally:
        db.rollback()
