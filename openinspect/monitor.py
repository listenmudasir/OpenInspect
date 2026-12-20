"""Local shadow monitoring. No output is a command to equipment."""

import argparse
import base64
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import sqlite3
import sys
import webbrowser
from zipfile import BadZipFile

from .reconcile import reconcile
from .trends import compare_blocks
from .ledger import Station, connect, initialize, review, verify

PAGE = Path(__file__).with_name("monitor.html")
QUERY = """SELECT seq,part,capture,line,lot,recorded,digest,result,pattern,
 (SELECT count(*) FROM reviews r WHERE r.seq=e.seq) AS revision,
 (SELECT label FROM reviews r WHERE r.seq=e.seq ORDER BY revision DESC LIMIT 1) AS label
 FROM events e """


def history(db, seq):
    return [
        dict(row)
        for row in db.execute(
            "SELECT * FROM reviews WHERE seq=? ORDER BY revision", (seq,)
        )
    ]


def summary(db, limit=500):
    row = db.execute(
        "SELECT digest,approved_by,approved_at,cutoff,timeout FROM station"
    ).fetchone()
    total = db.execute("SELECT count(*) FROM events").fetchone()[0]
    events = []
    for entry in db.execute(QUERY + "ORDER BY capture DESC,seq DESC LIMIT ?", (limit,)):
        item = dict(entry)
        item.update(json.loads(item.pop("result")))
        events.append(item)
    return dict(station=dict(row), total=total, events=events[::-1])


def snapshot(db, path, title):
    db.execute("BEGIN")
    try:
        data = summary(db)
        data["title"] = title
        for item in data["events"]:
            preview = db.execute(
                "SELECT preview FROM events WHERE seq=?", (item["seq"],)
            ).fetchone()[0]
            if preview:
                item["preview"] = base64.b64encode(preview).decode()
    finally:
        db.rollback()
    with path.open("x", encoding="utf-8") as stream:
        stream.write(
            PAGE.read_text(encoding="utf-8").replace(
                "/*SNAPSHOT*/null",
                json.dumps(data, allow_nan=False).replace("<", r"\u003c"),
            )
        )


def serve(path, launch=True):
    prefix = "/" + secrets.token_urlsafe(24) + "/"

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, body, kind="application/json", status=200):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") != host or not self.path.startswith(prefix):
                return self.send_error(404)
            key = self.path[len(prefix) :]
            if not key:
                return self.send(PAGE.read_bytes(), "text/html; charset=utf-8")
            with closing(connect(path)) as db:
                db.execute("BEGIN")
                if key == "summary":
                    return self.send(json.dumps(summary(db)).encode())
                resource, _, index = key.partition("/")
                if index.isdecimal() and len(index) < 18:
                    if resource == "history":
                        return self.send(json.dumps(history(db, int(index))).encode())
                    if resource == "preview":
                        row = db.execute(
                            "SELECT preview FROM events WHERE seq=?", (int(index),)
                        ).fetchone()
                        if row and row[0]:
                            return self.send(row[0], "image/jpeg")
            self.send_error(404)

        def do_POST(self):
            if (
                self.headers.get("Host") != host
                or self.headers.get("Origin") != "http://" + host
                or self.path != prefix + "review"
                or self.headers.get("Content-Type") != "application/json"
            ):
                return self.send_error(403)
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 4096:
                    raise ValueError("Invalid request size")
                data = json.loads(self.rfile.read(size))
                with closing(connect(path)) as db:
                    review(
                        db,
                        data["seq"],
                        data["revision"],
                        data["reviewer"],
                        data["label"],
                        data["note"],
                    )
                self.send(b"{}")
            except (ValueError, KeyError, TypeError, sqlite3.Error) as exc:
                self.send(json.dumps({"error": str(exc)}).encode(), status=409)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        host = f"127.0.0.1:{server.server_port}"
        url = "http://" + host + prefix
        print(url, flush=True)
        if launch:
            webbrowser.open(url)
        server.serve_forever()


def ingest(station, stream):
    failed = False
    for i, line in enumerate(stream, 1):
        try:
            record = station.process(json.loads(line))
        except (ValueError, TypeError, OverflowError) as exc:
            record = dict(
                decision="ERROR", input_line=i, error=str(exc), unrecorded=True
            )
        print(json.dumps(record, allow_nan=False), flush=True)
        failed |= record["decision"] == "ERROR"
    return int(failed)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in (
        "init",
        "ingest",
        "serve",
        "snapshot",
        "export",
        "backup",
        "verify",
        "report",
        "reconcile",
    ):
        cmd = sub.add_parser(action)
        cmd.add_argument("db", type=Path)
        if action == "init":
            cmd.add_argument("--runner", required=True, type=Path)
            cmd.add_argument("--approved-by", required=True)
            cmd.add_argument("--similarity", type=float, default=0.78)
            cmd.add_argument("--timeout-ms", type=float, default=1000)
        elif action == "ingest":
            cmd.add_argument("--root", type=Path, required=True)
            cmd.add_argument(
                "--input", type=Path, help="JSONL manifest, defaults to stdin"
            )
        elif action == "reconcile":
            cmd.add_argument(
                "--expected",
                type=Path,
                required=True,
                help="Independent CSV containing part,line,lot",
            )
        elif action == "serve":
            cmd.add_argument("--no-browser", action="store_true")
        elif action in ("snapshot", "backup"):
            cmd.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "init":
            print(
                initialize(
                    args.db,
                    args.runner,
                    args.approved_by,
                    args.similarity,
                    args.timeout_ms,
                )
            )
            return 0
        with closing(connect(args.db)) as db:
            if args.action == "reconcile":
                with args.expected.open(encoding="utf-8-sig", newline="") as roster:
                    report = reconcile(db, roster)
                print(json.dumps(report, indent=2))
                return 0 if report["status"] == "MATCH" else 2
            if args.action == "report":
                db.execute("BEGIN")
                records = summary(db)
                print(
                    json.dumps(
                        dict(
                            total=records["total"],
                            window=len(records["events"]),
                            lines=compare_blocks(records["events"]),
                        ),
                        indent=2,
                    )
                )
                return 0
            if args.action == "verify":
                print(json.dumps(verify(db)))
                return 0
            if args.action == "ingest":
                station = Station(db, args.root)
                if not args.input:
                    return ingest(station, sys.stdin)
                with args.input.open(encoding="utf-8") as stream:
                    return ingest(station, stream)
            if args.action == "serve":
                serve(args.db, not args.no_browser)
            elif args.action == "snapshot":
                snapshot(db, args.out, "Recorded inspections")
            elif args.action == "export":
                db.execute("BEGIN")
                for item in db.execute(
                    "SELECT seq,request,recorded,digest,result FROM events ORDER BY seq"
                ):
                    print(
                        json.dumps(
                            dict(
                                seq=item["seq"],
                                request=json.loads(item["request"]),
                                recorded=item["recorded"],
                                sha256=item["digest"],
                                result=json.loads(item["result"]),
                                reviews=history(db, item["seq"]),
                            )
                        )
                    )
            elif args.action == "backup":
                args.out.touch(mode=0o600, exist_ok=False)
                with closing(sqlite3.connect(args.out)) as target:
                    db.backup(target)
                    if target.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                        raise ValueError("Backup failed integrity check")
    except KeyboardInterrupt:
        return 130
    except (BadZipFile, ValueError, KeyError, OSError, sqlite3.Error, TypeError) as exc:
        parser.exit(1, f"Stopped: {exc}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
