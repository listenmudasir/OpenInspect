# OpenInspect

**Teach a visual inspector using known-good parts.** OpenInspect aligns new captures, marks unexpected changes and saves the evidence for review. It runs locally on a CPU with NumPy and OpenCV.

[Teach your own product](docs/teach.md) · [PCB results](benchmarks/teach-v1/scores.md) · [Reference-guided research](docs/world.md) · [Plan a physical trial](docs/teach.md#physical-pcb-shadow-trial) · [Compare learned methods](docs/localize.md) · [Architecture](ARCHITECTURE.md)

## Start locally

Use Python 3.10–3.13 in a virtual environment. From a terminal run

```sh
git clone https://github.com/listenmudasir/OpenInspect.git
cd OpenInspect
python -m pip install .
openinspect studio
```

Choose **Run VisA PCB1 example** to teach, calibrate and inspect 35 [real PCB photographs](examples/pcb1/README.md) from the checkout. Or load your own good parts, draw an inspection area and save a model for future batches. The application needs no cloud service, GPU, model download or defect annotations.

[![Local inspection of a VisA PCB1 board with component response, peak location and batch decisions](docs/assets/teach.png)](docs/teach.md)

The screenshot uses the larger study with 24 teaching and 50 calibration images. Photographs by [Zou et al., CC BY 4.0](NOTICE.md). OpenInspect aligns and annotates the view.

**What did the extra scales buy?** Across four PCB products, the multiscale method flagged **113/200 defective images** and **6/202 good images**. Single-scale variation flagged 92 and five respectively. Eleven defective images failed registration. All four studies remain on HOLD. [See successes, misses, timing and methods](benchmarks/teach-v1/README.md).

> Use for offline review and shadow trials. Keep independent QA in control. No real-image study has met all qualification requirements. [Readiness assessment](PRODUCTION_READINESS.md)

## Why OpenInspect?

**Does the extra labeling work pay off on this product?** OpenInspect compares a texture classifier, a normal patch memory and a model trained with defect masks. Each sees the same calibration and test images. You can identify which defects each method alone catches, how many good images go to review, and whether the response actually overlaps the defect.

| Locked test set | Texture classifier | Normal memory | Mask supervision |
| --- | ---: | ---: | ---: |
| PCB1 · defects found / 50 | 46 | 21 | 40 |
| PCB1 · good images flagged / 50 | 8 | 3 | 2 |
| Magnetic tiles · defects found / 34 | 2 | 17 | 27 |
| Magnetic tiles · good images flagged / 47 | 2 | 4 | 9 |

On PCB1, masks reduced false calls but cost six detections versus the classifier. On tiles they recovered many missed defects at a high review cost. **All six masked studies remain on HOLD.** See the [evidence and limitations](benchmarks/dense-v1/README.md) before choosing a detector. For component-specific checks against a board design use the [assembly workflow](docs/pcba.md).

## Browser-only reference comparison

[Open inspection Studio](https://listenmudasir.github.io/OpenInspect/) · [Explore benchmark evidence](https://listenmudasir.github.io/OpenInspect/explore.html) · [Review a shift](https://listenmudasir.github.io/OpenInspect/monitor.html) · [Inspect a PCB assembly](https://listenmudasir.github.io/OpenInspect/pcba.html)

[![OpenInspect Studio marking changes on the connector leads of a real VisA printed circuit board](docs/assets/web-studio.png)](https://listenmudasir.github.io/OpenInspect/)

**Try a bent pin.** Select region #1 on `013.JPG`, then switch between Capture, Reference, Response and Ground truth. Open `075.JPG` to see a defect the selected region misses. The photographs and masks are from [VisA by Zou et al.](NOTICE.md) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

**Inspect your own images.** Import a known-good reference and up to 50 captures. Draw an ROI, measure a known distance, inspect the batch and export the evidence. The browser processes files locally. [Studio guide](docs/studio.md) · [100-image failure analysis](benchmarks/studio-pcb1/README.md)

## Audit the published comparisons

From the installed checkout, verify archived scores and run the standalone packaging check.

```sh
python -m tools.teach_benchmark
python -m tools.dense_benchmarks
openinspect-compare benchmarks/dense-v1/pcb1 --volume 10000 --defects 100
python tools/check_demo.py
```

The comparison recomputes the saved decisions and projects the review load for 100 defects among 10,000 images. If PCB1 rates transferred unchanged, the masked model would generate 476 reviews and miss 20 defects. The classifier would generate 1,676 reviews and miss eight. Treat this as a planning scenario. [Fit a model and inspect your own batch](docs/localize.md).

On Windows create the environment with `py -m venv .venv` and use `.\.venv\Scripts\Activate.ps1` in PowerShell for activation. The check runs the [published inspection program](docs/runner.zip) on [five synthetic captures](examples/images). Expect **two CLEAR and three REVIEW** decisions.

## Run an inspection study

From the checkout, generate a labeled connector dataset, compare methods and build a standalone report. Use fresh output directories.

```sh
python tools/connectors.py data/connectors --packaging
python -m openinspect data/connectors --out runs/first
python -m tools.audit_benchmarks --study runs/first --out runs/evidence.html
```

Open **`runs/evidence.html`** to inspect the test scores and **`runs/first/index.html`** for image overlays and validation results. Both work offline. Reports can include private filenames, scores or images.

| Study outcome | Next step |
| --- | --- |
| **QUALIFIED** · exit 0 | Replay every test decision and peak with `python tools/replay.py data/connectors runs/first`. Passing applies only to this study. |
| **HOLD** · exit 2 | Inspect the report for a failed limit. The study saves evidence and withholds the runner. |
| **Input error** · exit 1 | Resolve the reported input or setup problem before interpreting results. |

For your own parts, [prepare separate fit, validation and test groups](docs/data.md). Run `python -m openinspect.studio data/parts --out runs/studio` to draw a region and set limits, or use the [registration CLI](docs/registration.md) for small fixture movements.

## Choose a workflow

| Engineering question | What to try |
| --- | --- |
| Can I inspect a stable view without collecting defective examples? | [Teach from good parts](docs/teach.md), review aligned responses and reconcile repeated captures with independent QA. |
| Can I rank unfamiliar captures before defect labels exist? | [Reference-guided open-world research](docs/world.md) compares good views or fixed text prompts. Results are uncalibrated review evidence, not pass/fail decisions. |
| Where is the response and does it overlap the labeled defect? | [Train and replay a CPU localizer](docs/localize.md) with mask overlays, connected regions, reporting zones and a paired error audit. |
| Which detector misses fewer defects at my false-call budget? | [Compare six normal-only methods and a supervised texture classifier](docs/methods.md). Add [ONNX patch memory](docs/learned.md) for a learned baseline. |
| Is a component missing, displaced or reversed? | [Check a top-side assembly](docs/pcba.md) using a BOM, placements or Gerber X3, fiducials and taught board images. Review offsets in mm and visual marking matches. Synthetic evaluation only. |
| Why did reviews rise on one line? | [Run the shadow station](docs/monitor.md). Filter by lot, compare repeated appearances and record QA assessments with the original decisions intact. |
| Did every planned part produce a usable capture? | [Reconcile a roster](docs/reconciliation.md) and investigate missing frames, errors and repeated bytes. Review [camera adapters and hardware limits](HARDWARE_COMPATIBILITY.md). |

[![Quality monitor with a synthetic review-rate increase on Press A and grouped inspection evidence](docs/assets/monitor.png)](https://listenmudasir.github.io/OpenInspect/monitor.html)

In the synthetic shift, reviews on Press A rose from **4 to 21 per 50**. Choose group **G03** to see a recurring missing contact. To try operator review locally, run `python -m tools.shadow_demo runs/shift --serve`.

## What worked and what failed

The browser lead detector flagged 11 of 50 defective boards on the previously examined PCB1 test split. It examines a small region and cannot establish whole-board quality. The table below covers the original recipe workflow. See the [separate dense comparison](benchmarks/dense-v1/scorecard.md) for all six localizer studies.

The [benchmark audit](BENCHMARKS.md) reproduced all 1,464 recorded decisions across eleven studies. Some studies reuse images. The only passing study uses generated connectors to test software packaging.

| Study | Defects detected | Good images flagged | Current result |
| --- | ---: | ---: | --- |
| [VisA PCB1–4, four separate models](benchmarks/open-data-2026-12-20/overhaul/README.md) | 154/200 | 12/202 | All four held |
| [Magnetic tiles, learned](docs/learned.md) | 17/34 | 6/47 | Hold |
| [Magnetic tiles, classical](benchmarks/open-data-2026-12-20/overhaul/tiles/results.json) | 5/34 | 5/47 | Hold |
| [DeepPCB, current input checks](docs/benchmarks.md#deeppcb--paired-inspection) | — | — | Blocked before scoring |
| [Registered connectors, synthetic](docs/registration.md) | 48/48 | 0/48 | Hold |
| [Packaging check, synthetic](docs/results.json) | 120/120 | 0/120 | Qualified |

The recorded studies required at least 90% recall, at most 5% false calls and at most 25 ms p95 for file read, decode and scoring. Current export checks apply one-sided 95% exact confidence bounds to the test rates. Timing excludes acquisition and line control. See [all results, historical exports and repeated timings](BENCHMARKS.md).

## Contribute

A useful contribution starts with a failure another engineer can reproduce. Share a [minimal issue](https://github.com/listenmudasir/OpenInspect/issues/new/choose) with generated inputs or help validate an item on the [roadmap](docs/roadmap.md). Keep factory images, camera credentials and restricted weights private.

[Contributor guide](CONTRIBUTING.md) · [Architecture](ARCHITECTURE.md) · [Validation protocol](VALIDATION_PROTOCOL.md) · [Data credits](NOTICE.md) · [MIT license](LICENSE)

Created by [Mudasir Hussain Bhat](https://github.com/listenmudasir).
