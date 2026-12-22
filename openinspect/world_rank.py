"""Zero-reference or normal-reference ranking without a product threshold."""

from html import escape
from time import perf_counter

import cv2
import numpy as np

from .backend import InspectionBackend
from .teach import decode, fingerprint
from .world import save, summary
from .world_data import digest


def respond(engine: InspectionBackend, im, method):
    data = engine.maps(im)
    scores = {k: summary(m) for k, m in data.items()}
    h, w = im.shape[:2]
    field = data[method]
    heat = cv2.resize(field, (w, h))
    peak = cv2.minMaxLoc(heat)[3]
    view = cv2.addWeighted(
        im,
        0.60,
        cv2.applyColorMap(
            cv2.normalize(heat, None, 0, 255, cv2.NORM_MINMAX, cv2.CV_8U),
            cv2.COLORMAP_INFERNO,
        ),
        0.4,
        0,
    )
    return scores, peak, view, field


def rank(
    engine: InspectionBackend,
    incoming,
    references,
    out,
    normal="",
    defect="",
):
    if out.exists():
        raise ValueError("Use a fresh ranking folder")
    paths = sorted(p for p in incoming.iterdir() if p.is_file())
    if not paths:
        raise ValueError("No captures")
    if len(references) > 8:
        raise ValueError("Choose at most eight references")
    seen = set()
    refs = []
    provenance = []
    for path in references:
        raw = path.read_bytes()
        frame = decode(raw)
        key = fingerprint(frame)
        if key in seen:
            raise ValueError("Duplicate reference")
        seen.add(key)
        refs.append(frame)
        provenance.append(dict(image=path.name, sha256=digest(raw)))
    engine.prepare(refs, normal, defect)
    method = "bank" if refs else "text"
    out.mkdir(parents=True)
    rows = []
    for i, path in enumerate(paths):
        row = dict(image=path.name, index=i)
        try:
            start = perf_counter()
            raw = path.read_bytes()
            row["sha256"] = digest(raw)
            im = decode(raw)
            key = fingerprint(im)
            if key in seen:
                raise ValueError("Duplicate or reference capture")
            seen.add(key)
            scores, peak, view, field = respond(engine, im, method)
            latency = 1000 * (perf_counter() - start)
            if not cv2.imwrite(str(out / f"{i:05}.jpg"), view):
                raise OSError("Overlay write failed")
            np.save(out / f"{i:05}.npy", field, allow_pickle=False)
            row.update(
                status="RANKED",
                score=scores[method],
                peak=peak,
                scores=scores,
                read_score_ms=latency,
            )
        except (OSError, ValueError, RuntimeError, cv2.error) as exc:
            row.update(status="ERROR", error=str(exc))
        rows.append(row)
    rows.sort(key=lambda r: (r["status"] != "ERROR", -r.get("score", 0)))
    result = dict(
        mode="UNCALIBRATED",
        method=method,
        normal=normal,
        defect=defect,
        backend=engine.info,
        references=provenance,
        records=rows,
    )
    save(out / "ranking.json", result)
    cards = []
    for r in rows:
        name = escape(r["image"])
        if "error" in r:
            cards.append(
                f"<article><b>ERROR · {name}</b><p>{escape(r['error'])}</p></article>"
            )
        else:
            url = f"{r['index']:05}.jpg"
            cards.append(
                f'<article><a href="{url}"><img src="{url}" alt="{name}" loading="lazy"></a><b>{name}</b> · {r["score"]:.5f}</article>'
            )
    title = "Reference comparison" if refs else "Text comparison"
    context = f"<p>{escape(normal)} ↔ {escape(defect)}</p>" if normal else ""
    page = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OpenInspect | Review order</title><style>body{font:15px/1.5 system-ui;color:#1b3141;background:#edf3f6;margin:3vw}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,335px),1fr));gap:16px}article{background:white;padding:16px;border-radius:10px;overflow-wrap:anywhere}img{width:100%}</style>"""
    page += f"<h1>OpenInspect · {title}</h1>{context}<p>Uncalibrated review order. Each overlay uses its own color range. Bright regions indicate relative response, including on good images. Inspect every part.</p><main>"
    (out / "index.html").write_text(
        page + "".join(cards) + "</main></html>", encoding="utf8"
    )
    return result
