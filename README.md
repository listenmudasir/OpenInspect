# OpenInspect

**Find an optical inspection recipe that meets your recall, false-call and latency limits.** Compare six classical CPU methods and an optional learned patch detector on the same labeled images, investigate mistakes, and export the selected method as an independent Python program.

[Interactive demo](https://listenmudasir.github.io/OpenInspect/) · [Use your own images](docs/data.md) · [Benchmark protocols](docs/benchmarks.md) · [Run an exported recipe](docs/deployment.md)

[![OpenInspect identifies a missing contact in a synthetic connector, marks the strongest response and shows the measured test outcomes.](docs/assets/report.webp)](https://listenmudasir.github.io/OpenInspect/)

The demo is a recorded run on generated connector images. **Inspection** shows the capture, reference and response map. **Recipes** compares candidates on the validation set. **Test results** lets you filter the locked recipe's decisions by outcome.

**Before a trial** · [Register moving parts](docs/registration.md) · [Handle errors and timeouts](docs/deployment.md#failure-handling) · [Production roadmap](docs/roadmap.md) · [MIT license](LICENSE)

OpenInspect evaluates files offline. Studio and the starter runner assume aligned captures. The CLI can learn fixture marks and reject poor alignment. Keep the existing quality process in control during evaluation.

## Learned inspection on CPU

[Run the ONNX workflow](docs/learned.md) · [Review all seven validation results](benchmarks/tiles-learned/results.json)

A frozen ResNet-18 encoder builds a memory of known-good patches. On magnetic tiles, it flagged **17 of 34** defective images, compared with **2 of 34** for the earlier classical recipe. False calls rose from 3 to 6 of 47 good images. Only 3 of the 17 flagged defects had a peak inside the annotated mask. The [defect-family audit](docs/learned.md#where-did-the-detector-respond) explains why this run stayed on hold.

## Quick start

Python 3.10+ · CPU · NumPy and OpenCV · No cloud account required

```sh
git clone https://github.com/listenmudasir/OpenInspect.git
cd OpenInspect
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python tools/connectors.py data/connectors
python -m openinspect.studio data/connectors --out runs/first
```

On Windows, activate with `.venv\Scripts\Activate.ps1` in PowerShell. Studio opens on localhost. Draw the inspection region or keep the full image, set the operating limits and select **Run comparison**. Reports remain available in the output directory after the server stops.

![Local Studio displaying a good reference capture with a selectable inspection region and editable operating limits.](docs/assets/studio.webp)

### Try the exported program

The repository includes a [starter runner](docs/runner.zip) and five [sample captures](examples/images). The command below extracts it into a temporary directory and checks all five predictions in a separate Python process.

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

Each study required at least 90% recall, at most 5% false calls and a **25 ms p95 limit for reading, decoding and scoring**. Scoring alone is shown for comparison. Each result counts **images or crops**, not individual defects or entire manufactured parts.

| Study | Selected method | Defect recall | Good images flagged | Score p95 | Read + score p95 | Export |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| [Connectors with registration](benchmarks/registered/results.json) | Edge tolerance | 48/48 | 0/48 | 2.37 ms | 4.43 ms | Yes |
| DeepPCB · current exposure checks | Input rejected | — | — | — | — | **Blocked** |
| [DeepPCB · historical run at 7bbe60b](benchmarks/pcb/results.json) | Edge tolerance | 283/299 · 94.6% | 2/88 · 2.3% | 0.54 ms | 2.09 ms | Yes |
| [Magnetic tiles · learned](benchmarks/tiles-learned/results.json) | Deep patch memory | 17/34 · 50.0% | 6/47 · 12.8% | 28.03 ms | 29.11 ms | **Hold** |
| [Magnetic tiles · exp3](benchmarks/tiles/results.json) | Binary core | 2/34 · 5.9% | 3/47 · 6.4% | 0.54 ms | 1.59 ms | **Hold** |
| [Generated connectors](docs/results.json) | Edge tolerance | 48/48 | 0/48 | 1.18 ms | 3.31 ms | Yes |

The current input guard rejects a nearly white PCB crop during fitting. The historical PCB experiment uses aligned, binarized images with some artificial defects. An earlier PCB study failed the false-call limit. The revised method was evaluated on a separate group. The tile study stretches unregistered crops to a common size. Its median reference is unreliable, so the failure applies to that setup. [See the splits, original results, limitations and reproduction commands](docs/benchmarks.md).

## How selection works

1. **Fit.** Learn a reference, variation statistics and patch features from known-good captures. Supply paired templates when the expected pattern changes per image.
2. **Validate.** Compare edge tolerance, smoothed difference, binary core, variation maps, patch memory and dark-spot detection. Place each threshold inside the validation score gap when one exists. Use a fixed method order for accuracy ties. Lock the selection before test scoring.
3. **Test.** Evaluate the locked recipe on a separate set. A failure at either stage blocks export. A hold still includes the evidence and individual scores.
4. **Export.** The runner contains the method, model parameters, inspection region and threshold. Input images stay local. Review reports and model files can contain sensitive visual information.

Read the [method notes](docs/methods.md) for details. A passing study is evidence for its test set only. Keep the existing quality process in control during trials.

## Development

```sh
python -m unittest discover -s tests -v
```

[Contributing](CONTRIBUTING.md) · [Data sources and credits](NOTICE.md) · [Report a problem](https://github.com/listenmudasir/OpenInspect/issues)

Created by [Mudasir Hussain Bhat](https://github.com/listenmudasir).
