"""Create an independent synthetic stream, including a burst of missing contacts."""

from pathlib import Path
from datetime import datetime, timedelta, timezone
import argparse
import json
import cv2
import numpy as np

from tools.connectors import fixture


def generate(folder):
    folder.mkdir(parents=True, exist_ok=False)
    rng = np.random.default_rng(5377)
    start = datetime(2026, 1, 12, 8, tzinfo=timezone.utc)
    truth = {}
    with (folder / "events.jsonl").open("w") as stream:
        for i in range(200):
            part = f"J8-{i + 1:04}"
            line = "Press B" if i % 2 else "Press A"
            kind = "good"
            if i in [6, 31, 43, 50, 86, 97, 116, 141, 161, 175, 191]:
                kind = "bridge"
            if i in [11, 29, 68, 83, 121, 156, 163, 185]:
                kind = "pit"
            if i >= 120 and i % 4 == 0:
                kind = "missing"
            image = fixture(rng, kind)
            if i == 151:
                image[:] = 0
                kind = "invalid"
            name = part + ".png"
            if not cv2.imwrite(str(folder / name), image):
                raise OSError(name)
            record = dict(
                part=part,
                line=line,
                lot=f"L-{41 + i // 50}",
                capture=(start + timedelta(seconds=12 * i)).isoformat(),
                image=name,
            )
            stream.write(json.dumps(record) + "\n")
            truth[part] = kind
    (folder / "truth.json").write_text(json.dumps(truth, indent=2))


def build(folder, report=None):
    from collections import defaultdict, Counter
    from contextlib import closing
    from openinspect.ledger import initialize, connect, Station, verify
    from openinspect.monitor import snapshot
    from tools.discovery_audit import evaluate

    generate(folder)
    db_path = folder / "demo.db"
    initialize(db_path, Path("docs/runner.zip"), "Synthetic demo")
    with closing(connect(db_path)) as db:
        station = Station(db, folder)
        for line in (folder / "events.jsonl").read_text().splitlines():
            station.process(json.loads(line))
        checks = verify(db)
        labels = json.loads((folder / "truth.json").read_text())
        groups = defaultdict(list)
        outcomes = defaultdict(Counter)
        for row in db.execute("SELECT part, pattern,result FROM events ORDER BY seq"):
            decision = json.loads(row["result"])["decision"]
            label = labels[row["part"]]
            outcomes[label][decision] += 1
            if row["pattern"]:
                groups[row["pattern"]].append(label)
        if report:
            snapshot(db, report, "J8 connector · Synthetic shift")
        print(
            json.dumps(
                dict(replay=checks, outcomes=outcomes, grouping=evaluate(groups)),
                indent=2,
            )
        )
    return db_path


if __name__ == "__main__":
    from openinspect.monitor import serve

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--snapshot", type=Path)
    parser.add_argument("--serve", action="store_true")
    args = parser.parse_args()
    db = build(args.folder, args.snapshot)
    if args.serve:
        serve(db)
