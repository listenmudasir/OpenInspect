# Top-side assembly inspection

[Inspect the paired crops](https://listenmudasir.github.io/OpenInspect/pcba.html) · [Synthetic run summary](../benchmarks/pcba/summary.json)

The offline inspector compares each populated location with the same location on a known-good assembly and an unpopulated board. Use it to investigate a controlled, fixed-view process. Keep the existing QA decision in force. No station approval, physical board identification, solder assessment, timeout enforcement or line I/O is included.

## Reproduce a study

From a checkout with Python 3.10+ and a fresh output path, run

```sh
python -m pip install .
python -m tools.pcba_demo data/assembly --repeats 5
openinspect-pcba data/assembly data/assembly/captures --truth data/assembly/truth.csv --out runs/assembly
```

The demo intentionally exits **1** for REVIEW. Exit 0 means every supplied file was CLEAR. Exit 2 indicates errors. A missing report, absent capture, timeout or failed process must be treated as an incomplete inspection. Without a truth manifest the tool cannot know which files never arrived.

Open `review.html` locally to compare flagged crops. `boards.json` records all site decisions, aligned coordinates, offsets, image digests, registration quality and processing times. `summary.json` records a design digest, revision, counts and optional evaluation. The HTML embeds image data. Treat every report as sensitive when working with customer designs.

## Prepare a board

Use the generated files as templates. Supply one revision per directory, with a separate capture directory containing only images. Verify camera geometry and BOM revision independently before running.

| File | Contract |
| --- | --- |
| `bom.csv` | One fitted part per row. Required columns are `Ref,Value,Package`. Optional `Marking` holds the exact printed code. Remove DNP positions from every input. |
| `placements.csv` | `Ref,PosX,PosY,Rot,Side`. Use package centers in mm, Y up, rotation counterclockwise in degrees and side top. Optional Val and Package must agree with BOM. |
| `components.gbr` | Alternative [Gerber X3](https://www.ucamco.com/files/downloads/file_en/376/the-gerber-x3-specification-2020-03_en.pdf) Component,L1,Top layer. Install with `python -m pip install '.[gerber]'`. Requires positive ComponentMain flashes with .C and .CRot. A copper layer cannot supply these data. If CSV and X3 are both present they must agree within 0.01 mm and 0.1°. |
| `golden.png`, `empty.png` | Independently verified populated and empty boards under the same illumination, focus, magnification and fixture. Decoded as grayscale. Ensure the golden part centers really meet nominal placement. Any systematic offset becomes a measurement bias. |
| `board.json` | Set revision, fiducials and a rule per package. Optional `"tolerances_mm": {"R1": 0.20}` overrides radial placement limits by designator. |

Use three or more well-spaced noncollinear fiducials in the form `[x_mm,y_mm,x_px,y_px]`. Pixel positions are integer target centers on the golden frame, measured from top left. Fit a common scale and rotation with at most 1 px residual. Use a flat board, corrected optics and known geometry. Check scale against a calibrated artifact. A similarity fit cannot correct lens distortion or board warp.

Each 21 × 21 px mark needs clear contrast, 20 px edge clearance and 30 px separation. Registration requires correlation ≥0.85, unambiguous peaks, ≤8 px per-axis mark motion, ≤1° rotation and ≤1 px fit residual. Failure produces ERROR. Aligned coordinates omit a 16 px border.

## Interpret findings

- Set `body_mm` to the local width and height including distinctive edges. Set `search_mm` wider than `tolerance_mm` with more than one spare pixel. Allow space around each site to avoid matching neighboring parts.
- An empty-site mean absolute difference ≤10 gray levels yields **missing**. Otherwise the best normalized template correlation across quarter turns must reach `min_match`. Weak matches or search-boundary peaks yield **unmatched**. Competing distinct poses within 0.035 yield **ambiguous**.
- **Displaced** means the measured center offset exceeds the radial limit. The last pixel inside the limit is **borderline**. Both require review. The one-pixel band is a heuristic. Establish measurement uncertainty on physical parts.
- A quarter turn gives **rotation**. Set `polarized` true for a visible 180° **polarity** cue. Unpolarized parts accept half turns. Small angular errors and electrically incorrect but visually identical parts can escape.
- For marked packages set `polarized` true and `mark_mm` to the centered code window. Whole-code correlation uses examples taught on the golden board within that package. A score below 0.80 or a lead below 0.08 over another code yields **unreadable**. A conflicting recognized code gives **marking**. Unknown codes can resemble taught codes. This is closed-set visual comparison with no general OCR.

## Evidence and limits

Optional `truth.csv` must list every filename once with columns `board,ref,family`. Use `board-00000.png,,good` or e.g. `board-00006.png,R1,missing`. The evaluator supports one labeled fault per board. A hit requires the correct site and family. Extra findings do not cancel a hit. Errors count against detection and against good-board clearance. Exact one-sided 95% binomial bounds assume independent trials. Repeated renderings violate that assumption.

Five repeats of one nine-site 800 × 608 synthetic board yielded 45/45 missing, 45/45 displaced, 45/45 quarter turns, 30/30 polarity and 15/15 marking substitutions localized correctly. All 30 good renders cleared. The generator adds small pose changes, brightness changes and noise. It shares geometry and artwork with the reference. Even assuming independence, the marking lower bound is only 81.9% and the good-board nonclear upper bound is 9.5%.

On a Core i9-10900E with Python 3.10, NumPy 2.2.6 and OpenCV 4.12, three sequential single-OpenCV-thread runs measured 20.88, 20.58 and 19.87 ms p95. Timing includes reading, hashing, decoding, registration and site checks on successful frames. It excludes setup, report rendering, camera and controller latency. Two earlier runs before skipping redundant symmetric poses and aligned resampling measured 22.39 and 25.30 ms. All site findings agreed. Host load and file caching can change these timings.

**Qualification remains on hold.** Next evaluate physical panels from unseen lots and shifts, including confusable markings, densely spaced parts, glare, focus variation and multiple simultaneous faults. Measure repeatability against independent metrology near each limit. Lock the setup before QA scoring and measure full trigger-to-result timing on the intended hardware.
