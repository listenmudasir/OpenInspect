"""Reconcile an independent roster against the complete station, including errors."""

from collections import defaultdict
import csv
from hashlib import sha256
import json

from .ledger import field


def reconcile(db, stream):
    reader = csv.DictReader(stream)
    if reader.fieldnames != ["part", "line", "lot"]:
        raise ValueError("Expected CSV header part,line,lot")
    expected = {}
    for row in reader:
        if None in row:
            raise ValueError(f"Extra CSV field on line {reader.line_num}")
        part = field(row["part"])
        if part in expected:
            raise ValueError(f"Duplicate expected part: {part}")
        expected[part] = (field(row["line"]), field(row["lot"]))
    if not expected:
        raise ValueError("Empty expected roster")
    seen = set()
    digests = defaultdict(list)
    unexpected, misrouted, errors, damaged = [], [], [], []
    for row in db.execute(
        "SELECT part,line,lot,digest,original,result FROM events ORDER BY seq"
    ):
        part = row["part"]
        seen.add(part)
        if part not in expected:
            unexpected.append(part)
        elif expected[part] != (row["line"], row["lot"]):
            misrouted.append(part)
        result = json.loads(row["result"])
        if result["decision"] not in ("CLEAR", "REVIEW"):
            errors.append(part)
        image = row["original"]
        if image is not None:
            digest = sha256(image).hexdigest()
            digests[digest].append(part)
            if digest != row["digest"]:
                damaged.append(part)
        elif row["digest"] or result["decision"] != "ERROR":
            damaged.append(part)
    findings = dict(
        missing=sorted(expected.keys() - seen),
        unexpected=unexpected,
        misrouted=misrouted,
        errors=errors,
        damaged=damaged,
        repeated_bytes=[ids for ids in digests.values() if len(ids) > 1],
    )
    return dict(
        status="INVESTIGATE" if any(findings.values()) else "MATCH",
        expected=len(expected),
        recorded=len(seen),
        **findings,
    )
