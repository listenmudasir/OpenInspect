"""Verify published sample outcomes without a local installation of OpenInspect."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def main():
    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile("docs/runner.zip") as archive:
            recipe = json.loads(archive.read("recipe.json"))
            summary = json.loads(Path("docs/results.json").read_bytes())
            if summary["status"] != "QUALIFIED" or recipe["status"] != "QUALIFIED":
                raise ValueError("Published study or runner is on hold")
            for key in (
                "method",
                "threshold",
                "limits",
                "qualification",
                "roi",
                "shape",
                "training_protocol",
            ):
                if recipe[key] != summary[key]:
                    raise ValueError(f"Published report and runner differ: {key}")
            if recipe["test_counts"] != {
                k: summary["test"][k] for k in ("tp", "fn", "fp", "tn")
            }:
                raise ValueError("Published test counts differ from runner")
            archive.extractall(folder)
        result = subprocess.run(
            [
                sys.executable,
                "inspect_image.py",
                str(Path("examples/images").resolve()),
            ],
            cwd=folder,
            capture_output=True,
            text=True,
        )
        rows = [json.loads(line) for line in result.stdout.splitlines()]
        actual = {row["image"]: row["decision"] for row in rows}
        names = [
            "J8-t001.png",
            "J8-t002.png",
            "J8-t049.png",
            "J8-t050.png",
            "J8-t051.png",
        ]
        expected = {n: "CLEAR" if i < 2 else "REVIEW" for i, n in enumerate(names)}
        if result.returncode != 2 or actual != expected:
            raise RuntimeError(f"Unexpected results {actual} {result.stderr}")
        print(actual)


if __name__ == "__main__":
    main()
