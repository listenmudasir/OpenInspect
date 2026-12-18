"""Check every test decision with an isolated copy of the exported program."""

import argparse
import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def replay(dataset, result):
    with (result / "test.csv").open() as stream:
        expected = {r["image"]: r for r in csv.DictReader(stream)}
    seen = set()
    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile(result / "runner.zip") as z:
            z.extractall(folder)
        for label in ("good", "defect"):
            base = Path("test") / label
            cmd = [sys.executable, "inspect_image.py", str((dataset / base).resolve())]
            if (dataset / "references").is_dir():
                cmd += ["--references", str((dataset / "references" / base).resolve())]
            run = subprocess.run(cmd, cwd=folder, text=True, capture_output=True)
            if run.returncode not in (0, 2):
                raise RuntimeError(run.stderr or run.stdout[:500])
            for line in run.stdout.splitlines():
                row = json.loads(line)
                key = (base / row["image"]).as_posix()
                ref = expected[key]
                if key in seen or (ref["decision"], int(ref["x"]), int(ref["y"])) != (
                    row["decision"],
                    *row["peak_xy"],
                ):
                    raise RuntimeError(f"Decision or location mismatch: {key}")
                seen.add(key)
        if expected.keys() != seen:
            raise RuntimeError("Missing test decisions")
        print(f"Agreed on {len(seen)} decisions and peak locations.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("result", type=Path)
    args = parser.parse_args()
    replay(args.dataset, args.result)
