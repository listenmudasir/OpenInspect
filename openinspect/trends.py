"""Descriptive comparisons within the most recent station window."""

from collections import Counter, defaultdict
from statistics import median


def compare_blocks(events):
    lines = defaultdict(list)
    for row in events:
        lines[row["line"]].append(row)
    report = {}
    for line, rows in lines.items():
        observed = [r for r in rows if r["decision"] != "ERROR"]
        labeled_good = [r for r in observed if r["label"] == "good"]
        labeled_defects = [r for r in observed if r["label"] == "defect"]
        stats = dict(
            captures=len(rows),
            errors=len(rows) - len(observed),
            scored=len(observed),
            flagged=sum(r["decision"] == "REVIEW" for r in observed),
            qa_good=len(labeled_good),
            qa_defect=len(labeled_defects),
            qa_false_calls=sum(r["decision"] == "REVIEW" for r in labeled_good),
            qa_misses=sum(r["decision"] == "CLEAR" for r in labeled_defects),
            comparison=None,
        )
        if len(observed) >= 100:
            previous, current = observed[-100:-50], observed[-50:]

            def block(values):
                return dict(
                    start=values[0]["capture"],
                    end=values[-1]["capture"],
                    flagged=sum(r["decision"] == "REVIEW" for r in values),
                    median_score=median(r["score"] for r in values),
                )

            a, b = block(previous), block(current)
            seen = {r["pattern"] for r in previous}
            recent = Counter(r["pattern"] for r in current if r["pattern"])
            stats["comparison"] = dict(
                previous=a,
                current=b,
                rate_alert=b["flagged"] - a["flagged"] >= 5,
                emerging=[
                    dict(pattern=k, count=n)
                    for k, n in sorted(recent.items())
                    if k not in seen and n >= 3
                ],
            )
        report[line] = stats
    return report
