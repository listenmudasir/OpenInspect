"""Self-contained paired crops for offline engineering review."""

import base64
from html import escape


import cv2


def thumbnail(image):
    ok, encoded = cv2.imencode(".png", image)
    if not ok:
        raise ValueError("Could not encode review crop")
    return base64.b64encode(encoded).decode("ascii")


def review(row):
    title = f"<h2>{escape(row['board'])} &nbsp; {row['status']}</h2>"
    if row["status"] == "ERROR":
        return title + f"<p>{escape(row['error'])}</p>"
    if row["status"] == "CLEAR":
        return ""
    cards = []
    for s in row["sites"]:
        if not s["findings"]:
            continue
        pair = "".join(
            f'<figure><img alt="{label}" src="data:image/png;base64,{image}"><figcaption>{label}</figcaption></figure>'
            for label, image in zip(("Golden", "Observed"), s.pop("_images"))
        )
        notes = []
        if "distance_mm" in s:
            notes.append(
                f"Offset {s['distance_mm']:.3f} mm · limit {s['tolerance_mm']:.3f} mm · {s['rotation_delta_deg']}°"
            )
        if s["expected_mark"]:
            notes.append(
                f"Mark {escape(s['expected_mark'])} expected · {escape(s.get('observed_mark', 'unknown'))} observed"
            )
        cards.append(
            f"<section>{pair}<div><strong>{escape(s['ref'])} · {', '.join(s['findings'])}</strong><p>{'<br>'.join(notes)}</p></div></section>"
        )
    return title + "".join(cards)


def page(summary, cards):
    counts = " · ".join(f"{n} {label}" for label, n in summary["counts"].items())
    return (
        """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>OpenInspect · Assembly review</title>
<style>
body{background:#101922;color:#edf5fc;font:16px/1.5 system-ui;margin:4vw auto;padding:0 4vw;max-width:850px}
h1{font-size:clamp(26px,4vw,42px);margin:6px 0}h2{font:16px monospace;margin-top:32px}
section{display:flex;align-items:center;flex-wrap:wrap;border:1px solid #344353;border-radius:10px;background:#172533;padding:16px;gap:18px}
figure{margin:0;text-align:center}img{width:min(32vw,155px);image-rendering:pixelated}
figcaption,p{color:#bccbd9;margin:5px 0}strong{color:#ffcd84;font-size:20px}b{color:#60ded0;letter-spacing:1px}
</style><body><b>OPENINSPECT / OFFLINE REVIEW</b>"""
        + f"""<h1>Assembly · {escape(summary["revision"])}</h1>
<p>{counts}</p><p>Flagged sites and errors only. Crops follow the nominal package orientation.
Offsets are relative to the taught board. Verify each finding independently.</p>
{"".join(cards)}</body></html>"""
    )
