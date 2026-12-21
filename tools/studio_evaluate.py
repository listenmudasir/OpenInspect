"""Evaluate fixed Studio settings on all PCB1 test rows using browser image decoding."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

from studio_samples import MANIFEST, OUT, ROOT

ENGINE = ROOT / "docs/studio/engine.js"
SETTINGS = dict(
    roi=dict(x=443, y=763, width=440, height=174), threshold=65, minimum=135, radius=6
)
JS = """async ({image,mask,settings})=>{
  async function frame(path){
    const bitmap=await createImageBitmap(await (await fetch(path)).blob());
    const c=document.createElement('canvas');
    c.width=bitmap.width;c.height=bitmap.height;
    const ctx=c.getContext('2d');
    ctx.drawImage(bitmap,0,0);bitmap.close();
    return ctx.getImageData(0,0,c.width,c.height);
  }
  if(!window.ref)window.ref=await frame('/ref.jpg');
  const capture=await frame(image);
  const annotation=mask?await frame(mask):null;
  try{
    const r=inspect(window.ref,capture,settings,annotation);
    return {decision:r.status,orientation:r.pose.orientation,regions:r.regions.length,correlation:r.pose.quality,
        iou:r.overlap?.iou,overlap_px:r.overlap?.intersection};
  }catch(e){return {decision:'ERROR',error:e.message};}
}"""


def evaluate(root, out, chrome, half_turn):
    settings = dict(SETTINGS, allowHalfTurn=half_turn)
    with MANIFEST.open() as stream:
        rows = [r for r in csv.DictReader(stream) if r["openinspect_split"] == "test"]
    resources = {"/ref.jpg": OUT / "0687.JPG"}
    for row in rows:
        image = root / row["source_image"]
        if sha256(image.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(f"Image digest mismatch: {image}")
        for key in ("source_image", "source_mask"):
            if row[key]:
                resources["/" + row[key]] = root / row[key]

    def serve(route):
        url = route.request.url
        if url == "http://studio.test/":
            route.fulfill(
                content_type="text/html", body="<!doctype html><title>Run</title>"
            )
        elif url.removeprefix("http://studio.test") in resources:
            route.fulfill(path=resources[url.removeprefix("http://studio.test")])
        else:
            route.abort()

    results = []
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=chrome, chromium_sandbox=True)
        version = browser.version
        page = browser.new_page()
        page.route("**/*", serve)
        page.goto("http://studio.test/")
        page.add_script_tag(path=ENGINE)
        for row in rows:
            data = page.evaluate(
                JS,
                dict(
                    image="/" + row["source_image"],
                    mask="/" + row["source_mask"] if row["source_mask"] else None,
                    settings=settings,
                ),
            )
            results.append(
                dict(file=row["prepared_image"], label=row["openinspect_label"], **data)
            )
        browser.close()
    summary = dict(
        engine_sha256=sha256(ENGINE.read_bytes()).hexdigest(),
        chromium=version,
        reference="0687.JPG",
        settings=settings,
    )
    for label in ("good", "defect"):
        summary[label] = {
            decision: sum(
                r["label"] == label and r["decision"] == decision for r in results
            )
            for decision in ("CLEAR", "REVIEW", "ERROR")
        }
    summary["defects_with_mask_overlap"] = sum(
        (r.get("overlap_px") or 0) > 0 for r in results
    )
    out.mkdir(parents=True, exist_ok=False)
    with (out / "test.csv").open("w", newline="") as file:
        writer = csv.DictWriter(
            file,
            fieldnames="file label decision orientation regions correlation iou overlap_px error".split(),
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(results)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--chrome")
    parser.add_argument("--half-turn", action="store_true")
    args = parser.parse_args()
    evaluate(args.source, args.out, args.chrome, args.half_turn)
