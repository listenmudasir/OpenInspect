# OpenInspect

**Inspect images, group recurring visual anomalies and track quality changes by production line and lot.** OpenInspect runs locally on a CPU. Compare six normal-only classical scorers, a supervised classical spatial-texture classifier, and an optional ONNX patch detector, then run an approved recipe alongside an existing inspection process.

[Explore the quality monitor](https://listenmudasir.github.io/OpenInspect/monitor.html) · [Compare detectors](https://listenmudasir.github.io/OpenInspect/) · [Station guide](docs/monitor.md) · [Measured results](docs/benchmarks.md) · [Fresh open-dataset re-evaluation](benchmarks/open-data-2026-12-20/README.md) · [MIT license](LICENSE)

[![Synthetic shift showing a rising review rate, recurring visual groups and inspection evidence](docs/assets/monitor.png)](https://listenmudasir.github.io/OpenInspect/monitor.html)

### Investigate a shift

In the generated J8 example, Press A jumped from **4 to 21 flagged parts per 50**. Select G03 to inspect a recurring missing contact. The [grouping study](docs/discovery.md) also shows where this approach failed on real tile images. Groups suggest what to investigate. They cannot establish a cause.

After cloning the repository, run the following in a Python 3.10+ virtual environment.

```sh
python -m pip install .
python -m tools.shadow_demo runs/shift --serve
```

This creates a fresh 200-capture stream, replays the stored decisions and opens the local review screen. Reopen it with `openinspect-monitor serve runs/shift/demo.db`. The online snapshot is read-only.

**Operating scope** · Local shadow inspection with file input, persistent evidence and human review. No direct camera trigger or machine control. Keep the current quality process in charge. [Registration](docs/registration.md) · [Error handling](docs/deployment.md#failure-handling) · [Production roadmap](docs/roadmap.md)

## Current product status — 2026-12-20

**Offline evaluation prototype; not production-ready.** The 90% recall, 5%
false-call, 25 ms p95 and one-sided 95% confidence gates are implemented, but
no current public benchmark qualifies. VisA PCB recall pooled across four
separate models is 77%; Magnetic Tile recall is 14.7%; DeepPCB is blocked by
the exposure guard. These are image-level retrospective results, not evidence
of industrial generalization. See the [full benchmark record](benchmarks/open-data-2026-12-20/README.md).

**Top-side PCB assembly inspection** now has a separate offline workflow.
[Review 180 synthetic findings](https://listenmudasir.github.io/OpenInspect/pcba.html) · [Run it on a board design](docs/pcba.md)

The inspector checks a BOM against placements or Gerber X3 component data,
aligns captures using fiducials and reports missing, displaced, rotated,
reversed and differently marked parts by designator. Three runs over 210
generated nine-site boards measured **19.9–20.9 ms p95** for file input and
inspection on one CPU. Physical panels, solder joints, 3D paste measurements
and end-to-end line timing remain unqualified. See [product requirements](PRODUCT_REQUIREMENTS.md).

File-based shadow monitoring and simulated/software camera adapters exist.
Physical cameras, triggers, PLCs, line timing, recovery, production packaging
and plant QA validation remain untested. Use the product for offline studies
and controlled non-actuating demos only; do not use it to control production
equipment. See the [production-readiness assessment](PRODUCTION_READINESS.md).

## Learned inspection on CPU · historical comparison

[Run the ONNX workflow](docs/learned.md) · [Review all seven validation results](benchmarks/tiles-learned/results.json)

A frozen ResNet-18 encoder builds a memory of known-good patches. On magnetic tiles, it flagged **17 of 34** defective images, compared with **2 of 34** for the earlier classical recipe. False calls rose from 3 to 6 of 47 good images. Only 3 of the 17 flagged defects had a peak inside the annotated mask. The [defect-family audit](docs/learned.md#where-did-the-detector-respond) explains why this run stayed on hold.

## Quick start

[![Connector capture and inspection response in the recipe workbench](docs/assets/report.webp)](https://listenmudasir.github.io/OpenInspect/)

Use the recipe workbench for a new study. Studio and the starter ZIP assume aligned captures. The CLI supports [fiducial registration](docs/registration.md).

Python 3.10+ · CPU · NumPy and OpenCV · No cloud account required

```sh
git clone https://github.com/listenmudasir/OpenInspect.git
cd OpenInspect
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python tools/connectors.py data/connectors --packaging
python -m openinspect.studio data/connectors --out runs/first
```

On Windows, activate with `.venv\Scripts\Activate.ps1` in PowerShell. Studio opens on localhost. Draw the inspection region or keep the full image, set the operating limits and select **Run comparison**. Reports remain available in the output directory after the server stops.

![Local Studio displaying a good reference capture with a selectable inspection region and editable operating limits.](docs/assets/studio.webp)

## Hardware camera support

[Run the five-frame reconciliation check](docs/reconciliation.md) before connecting equipment. It compares the entire station with an independent part roster and flags missing captures, conflicts, errors and repeated image bytes.

OpenInspect exposes hardware through a hardware-neutral camera adapter:

- UVC and OpenCV-compatible USB cameras.
- Network cameras and RTSP streams.
- Recorded image directories.
- Simulated cameras for integration tests.
- Basler cameras through the optional `pypylon` package.
- Generic GenICam devices through the optional `harvesters` package.
- Additional vendor SDKs through Python entry points in the
  `openinspect.camera_adapters` group.

Discover local UVC and Basler devices:

```sh
python -m pip install -e ".[cameras]"
openinspect-camera discover
```

Set up the local shadow station and run a simulated stream. Set image dimensions
to match the approved recipe; this sample uses the repository runner geometry.
It is a software smoke test, not an inspection-performance demonstration.

```sh
mkdir -p runs/captures
openinspect-monitor init runs/live.db --runner docs/runner.zip \
  --approved-by "Local test"
openinspect-camera run --db runs/live.db --root runs/captures \
  --adapter simulated --width 512 --height 308 --frames 100 \
  --fps 10 --line Press-A --lot LIVE
```

For GenICam, install the camera vendor's GenTL producer and supply its CTI path:

```sh
openinspect-camera run --db runs/live.db --root runs/captures \
  --adapter genicam --genicam-cti /path/to/vendor/producer.cti \
  --camera SERIAL_NUMBER --frames 100 --line Press-A --lot LIVE
```

Vendor SDK dependencies and physical cameras are not exercised by software
tests. This synchronous shadow runner does not provide hard cancellation of
blocked SDK calls, hardware triggering, or PLC outputs. Treat timing, trigger
synchronization and recovery as unvalidated until measured on the target
installation. See
[HARDWARE_COMPATIBILITY.md](HARDWARE_COMPATIBILITY.md).

### Try the exported program

The original 96-image connector study remains on hold. The [separate 240-image synthetic packaging test](docs/benchmarks.md#connector-fixture--software-regression) passed the same limits. The repository includes its [starter runner](docs/runner.zip) and five [sample captures](examples/images). The command below extracts it into a temporary directory and checks all five predictions in a separate Python process.

```sh
python tools/check_demo.py
```

For your own study, use the same workflow from the command line.

```sh
python -m openinspect data/connectors --out runs/batch --min-recall 0.90 --max-false 0.05 --max-ms 25
python runs/batch/runner/inspect_image.py examples/images --overlays runs/evidence
```

A runner that finds images for review returns exit code 2. If the study itself returns 2, open `runs/batch/index.html` to investigate the hold. No runner is exported for that study.

## What worked and what failed

Each study required at least 90% recall, at most 5% false calls and a **25 ms p95 limit for reading, decoding and scoring**. Current exports additionally require one-sided 95% exact Clopper–Pearson test bounds: the recall lower bound must meet 90%, and the false-call upper bound must stay at or below 5%. Scoring alone is shown for comparison. Each result counts **images or crops**, not individual defects or entire manufactured parts.

| Study | Selected method | Defect recall | Good images flagged | Score p95 | Read + score p95 | Export |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| [Connectors with registration](benchmarks/registered/results.json) | Edge tolerance | 48/48 | 0/48 | 2.37 ms | 4.43 ms | Yes |
| DeepPCB · current exposure checks | Input rejected | — | — | — | — | **Blocked** |
| [DeepPCB · historical run at 7bbe60b](benchmarks/pcb/results.json) | Edge tolerance | 283/299 · 94.6% | 2/88 · 2.3% | 0.54 ms | 2.09 ms | Yes |
| [Magnetic tiles · learned](benchmarks/tiles-learned/results.json) | Deep patch memory | 17/34 · 50.0% | 6/47 · 12.8% | 28.03 ms | 29.11 ms | **Hold** |
| [Magnetic tiles · pre-overhaul](benchmarks/tiles/results.json) | Binary core | 2/34 · 5.9% | 3/47 · 6.4% | 0.54 ms | 1.59 ms | **Hold** |
| [Magnetic tiles · post-overhaul](benchmarks/open-data-2026-12-20/overhaul/tiles/results.json) | Variation map | 5/34 · 14.7% | 5/47 · 10.6% | 0.65 ms | 1.68 ms | **Hold** |
| [VisA PCB1 · post-overhaul](benchmarks/open-data-2026-12-20/overhaul/visa/pcb1/results.json) | Supervised spatial texture | 46/50 · 92.0% | 8/50 · 16.0% | 14.80 ms | 24.84 ms | **Hold** |
| [VisA PCB2 · post-overhaul](benchmarks/open-data-2026-12-20/overhaul/visa/pcb2/results.json) | Supervised spatial texture | 36/50 · 72.0% | 0/50 · 0.0% | 14.75 ms | 24.20 ms | **Hold** |
| [VisA PCB3 · post-overhaul](benchmarks/open-data-2026-12-20/overhaul/visa/pcb3/results.json) | Supervised spatial texture | 28/50 · 56.0% | 1/51 · 2.0% | 14.15 ms | 22.28 ms | **Hold** |
| [VisA PCB4 · post-overhaul](benchmarks/open-data-2026-12-20/overhaul/visa/pcb4/results.json) | Supervised spatial texture | 44/50 · 88.0% | 3/51 · 5.9% | 14.07 ms | 22.08 ms | **Hold** |
| [Original synthetic connectors](benchmarks/connectors-held/results.json) | Edge tolerance | 48/48 | 0/48 | 1.05 ms | 2.87 ms | **Hold** |
| [Separate synthetic packaging test](docs/results.json) | Edge tolerance | 120/120 | 0/120 | 1.24 ms | 3.47 ms | Yes |

The historical connector and DeepPCB rows that say “Yes” were exported under the earlier point-estimate gate; they are not current statistical qualification evidence. The classical overhaul improved PCB recall but all four VisA categories still fail qualification; the tile result also remains poor. DeepPCB is still blocked by the input guard. Public-image reruns do not establish industrial generalization. [See the pre-overhaul baselines, post-overhaul results, splits and limitations](benchmarks/open-data-2026-12-20/README.md).

## How selection works

1. **Fit.** Learn a reference, variation statistics and patch features from known-good captures. Supply paired templates when the expected pattern changes per image.
2. **Validate.** Compare the six normal-only scorers and supervised spatial-texture classifier. The supervised method trains on a deterministic, group-separated subset of labeled validation images; the remaining validation images calibrate thresholds and rank candidates. Lock the selection before test scoring.
3. **Test.** Evaluate the locked recipe on a separate set. A failure at either stage blocks export. A hold still includes the evidence and individual scores.
4. **Export.** The runner contains the method, model parameters, inspection region and threshold. Input images stay local. Review reports and model files can contain sensitive visual information.

Read the [method notes](docs/methods.md) for details. A passing study is evidence for its test set only. Keep the existing quality process in control during trials.

## Development

```sh
python -m unittest discover -s tests -v
```

[Contributing](CONTRIBUTING.md) · [Data sources and credits](NOTICE.md) · [Report a problem](https://github.com/listenmudasir/OpenInspect/issues)

Created by [Mudasir Hussain Bhat](https://github.com/listenmudasir).
