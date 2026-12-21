# OpenInspect

**Automated optical inspection on a CPU.** Compare defect detectors on your own images, inspect the mistakes behind a score, and replay a qualified recipe alongside an existing quality process.

[Open inspection Studio](https://listenmudasir.github.io/OpenInspect/) · [Explore benchmark evidence](https://listenmudasir.github.io/OpenInspect/explore.html) · [Review a shift](https://listenmudasir.github.io/OpenInspect/monitor.html) · [Inspect a PCB assembly](https://listenmudasir.github.io/OpenInspect/pcba.html)

[![OpenInspect Studio marking changes on the connector leads of a real VisA printed circuit board](docs/assets/web-studio.png)](https://listenmudasir.github.io/OpenInspect/)

**Try a bent pin.** Select region #1 on `013.JPG`, then switch between Capture, Reference, Response and Ground truth. Open `075.JPG` to see a defect the selected region misses. The photographs and masks are from [VisA by Zou et al.](NOTICE.md) under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

**Inspect your own images.** Import a known-good reference and up to 50 captures. Draw an ROI, measure a known distance, inspect the batch and export the evidence. The browser processes files locally. [Studio guide](docs/studio.md) · [100-image failure analysis](benchmarks/studio-pcb1/README.md)

> **Scope** · Offline evaluation and shadow monitoring. No public real-image study meets the current qualification rule. Keep production decisions with the existing QA process. [Readiness assessment](PRODUCTION_READINESS.md)

## Quick start

The [browser Studio](https://listenmudasir.github.io/OpenInspect/) needs no installation. For the separate Python comparison and qualification workflow, use Python 3.10–3.13 in a virtual environment. The starter example runs locally without a GPU, camera or dataset download.

```sh
git clone https://github.com/listenmudasir/OpenInspect.git
cd OpenInspect
python3 -m venv .venv
source .venv/bin/activate
python -m pip install .
python tools/check_demo.py
```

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
| Which detector misses fewer defects at my false-call budget? | [Compare six normal-only methods and a supervised texture classifier](docs/methods.md). Add [ONNX patch memory](docs/learned.md) for a learned baseline. |
| Is a component missing, displaced or reversed? | [Check a top-side assembly](docs/pcba.md) using a BOM, placements or Gerber X3, fiducials and taught board images. Review offsets in mm and visual marking matches. Synthetic evaluation only. |
| Why did reviews rise on one line? | [Run the shadow station](docs/monitor.md). Filter by lot, compare repeated appearances and record QA assessments with the original decisions intact. |
| Did every planned part produce a usable capture? | [Reconcile a roster](docs/reconciliation.md) and investigate missing frames, errors and repeated bytes. Review [camera adapters and hardware limits](HARDWARE_COMPATIBILITY.md). |

[![Quality monitor with a synthetic review-rate increase on Press A and grouped inspection evidence](docs/assets/monitor.png)](https://listenmudasir.github.io/OpenInspect/monitor.html)

In the synthetic shift, reviews on Press A rose from **4 to 21 per 50**. Choose group **G03** to see a recurring missing contact. To try operator review locally, run `python -m tools.shadow_demo runs/shift --serve`.

## What worked and what failed

The browser lead detector flagged 11 of 50 defective boards on the previously examined PCB1 test split. It examines a small region and cannot establish whole-board quality. The table below covers the separate Python studies.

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
