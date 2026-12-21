# Inspect a batch with a frozen CPU model

Use this workflow for repeated views of one part or material, with known good captures and labeled defect examples. It produces a review queue, pixel maps and a paired comparison against two baselines. The model runs locally with ONNX Runtime. The [six real-image studies](../benchmarks/dense-v1/scorecard.md) show how often each method fails.

For paired board templates or rigid registration use the [recipe workflow](../README.md#run-an-inspection-study). This model assumes a consistent camera pose and field of view. It has no alignment step. For component presence against design coordinates see [PCBA](pcba.md).

## 1. Install and verify

From a clean checkout on Linux, using Python 3.10 or 3.11, run the following. The base package can audit the published comparisons without downloading any neural network.

```sh
git clone https://github.com/listenmudasir/OpenInspect.git
cd OpenInspect
python3 -m venv .venv
source .venv/bin/activate
python -m pip install ".[learned]" numpy==2.2.6 opencv-python-headless==4.12.0.88 onnxruntime==1.23.2 onnx==1.16.0
python -m tools.dense_benchmarks
python -m pip install torch==2.5.1 torchvision==0.20.1 --index-url https://download.pytorch.org/whl/cpu
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python tools/export_dense.py runs/dense.onnx
```

Export downloads the TorchVision weights once if absent and compares three tensors against PyTorch. Keep the exact ONNX file with the study. Only load trusted inputs and models. See [third-party terms](../NOTICE.md). Subsequent inspection requires the learned extra, without PyTorch or the ONNX exporter.

## 2. Freeze the problem before fitting

Pick one product revision, optics setup and inspection field. Define the smallest actionable defect and the acceptable misses and false calls with QA. Verify that the defect remains visible after resizing to 320 × 320. For fine-pitch work capture a smaller field of view or prepare consistent crops. Assign whole boards to splits **before** cropping. Reserve later lots for an independent check.

```text
data/parts/
  fit/good/             known good, at least 3 images
  validation/good/      at least 6 independent groups
  validation/defect/    at least 6 independent groups
  test/good/            at least 3 images
  test/defect/          at least 3 images
  groups.csv            recommended for physical part IDs
```

Use fixed-size 8-bit grayscale or three-channel images, at least 40 pixels per axis. Use one file per capture. Include every image exactly once in the optional CSV with columns `image,group`, for example `validation/defect/J8-02.png,board-204`. Keep all captures of one part together. Validation groups must have one label. Without the CSV the grouping unit is a file. Exact duplicate images are rejected. Near duplicates, physical independence and correct labels require your review.

```sh
openinspect-localize plan data/parts
```

Paint the printed defect paths in a parallel directory such as `data/labels/validation/defect/J8-02.png`. Use a single-channel 8-bit PNG at the original size with foreground above zero. Paint the actual defect, including all instances. Supply a nonempty mask for each printed image. Omit the entire `--masks` option to fit the normal memory as primary. Both modes require labeled validation defects for calibration and the image classifier.

For a localization audit supply `data/labels/test/defect/*.png` for **every** defective test image or omit the test mask directory completely. Empty test masks indicate unknown location. The image still counts. Optional `data/labels/families.csv` uses columns `image,family`, for example `test/defect/J8-07.jpg,bent-pin`. Family counts use masked test evaluation.

## 3. Fit, compare and replay

Use fresh output directories. An exit code of 2 from study means HOLD. The evidence remains available for investigation. Exit 1 indicates invalid data or another error.

```sh
openinspect-localize study data/parts --encoder runs/dense.onnx --masks data/labels \
  --min-recall 0.90 --max-false 0.05 --max-ms 25 --out runs/study
openinspect-compare runs/study --volume 10000 --defects 100
openinspect-localize replay runs/study data/parts --encoder runs/dense.onnx \
  --masks data/labels --out runs/audit
```

Omit replay's `--masks` if test masks are unavailable. Open `runs/audit/index.html`. Orange pixels exceed the cutoff, yellow marks the peak on flagged images, magenta outlines the annotation and cyan marks reporting zones. Replay checks each listed test capture's digest, decision, peak and score (relative and absolute tolerances of 1e-5). It checks supplied masks against recorded hashes when available. A missing file or mismatch produces an error.

Compare reports paired disagreements and a workload scenario. For volume N with D defective units, expected misses are D × (1 − recall), and expected reviews are D × recall + (N − D) × false-call rate. These estimates assume one image per unit and unchanged class-conditional rates. Remeasure them on the line.

## 4. Inspect new captures

Use a separate flat directory of unlabeled files from the same setup. For example, to count responses around a connector and an adjacent pad on a 1404 × 1070 image, define rectangles as [left, top, width, height] in pixels from the top left.

```sh
echo '{"connector":[500,280,240,520],"pad":[740,280,100,160]}' > runs/zones.json
openinspect-localize inspect runs/study incoming --encoder runs/dense.onnx \
  --zones runs/zones.json --px-per-mm 20 --out runs/batch
```

Replace 20 with your measured scale or omit it. Omit both optional arguments to inspect the entire frame without calibration. Zones report overlap with each connected response and never suppress out-of-zone findings. Projected areas and bounding dimensions describe the response, which can spread beyond the defect. They cannot establish scratch length or a dimensional tolerance.

- `index.html` and the PNGs give a local review grid, overlays and binary masks.
- `records.jsonl` gives per-file decisions, scores, hashes, coordinates and connected regions. `batch.json` binds the batch to the study and records the settings and totals.
- REVIEW means inspect the evidence. NO_SIGNAL means no score exceeded the cutoff. ERROR requires investigation. Missing expected captures require reconciliation with an external roster. Folder inspection only knows the files present.
- Batch exit 0 means processing completed without file errors, including for held models. Exit 1 indicates an error. Keep normal QA in charge of disposition. Never route these outputs directly to a PLC.

## What the comparison controls

1. **Partition.** Hash-sort validation groups within each class. Use the first half (rounded down) for supervised fitting and the remainder for calibration. Select one image from each of up to 128 fit groups deterministically. All methods receive the same available captures and calibration roster. The type of supervision differs.
2. **Classical.** Fit the existing class-balanced ridge classifier on grayscale spatial texture features using fit normals and support labels. Its peak is a coarse attribution. It has no segmentation output.
3. **Dense features.** Resize directly to a square, which can distort geometry. Apply ImageNet normalization and frozen MobileNetV3 Small layers 0–11. Pool taps 1, 3, 6, 8 and 11 with 3 × 3 means, resize and normalize each feature vector per scale, then concatenate into a 40 × 40 × 224 grid.
4. **Memory.** Draw 128 patches per selected normal image, sample up to 4,096, then greedily retain up to 256 by farthest-first selection in a seeded 32-dimensional projection. Score by nearest Euclidean distance in the original descriptor space. This is a bounded [PatchCore-inspired](https://arxiv.org/abs/2106.08265) baseline. It uses normal features only during fitting and labeled defects at calibration.
5. **Masked.** Reuse the normal samples. Draw 64 patches with replacement per positive support image from cells with coverage ≥ min(0.15, half the maximum coverage). Fit a linear predictor of −1 and +1 with equal class weight, centering at the midpoint of the class means and using ridge penalty 0.002. Both dense methods interpolate the score grid to input size and use the maximum pixel score.
6. **Lock.** Start at the lowest observed good cutoff within the false-call budget. Move into the gap between the weakest retained defect and the nearest good below it. If no defect clears the initial cutoff, use the largest good score. Only scores strictly above the cutoff trigger review. Write all thresholds and the primary choice to `locked.json` before test scoring. Mask input chooses masked, otherwise memory. Never switch based on test results.
7. **Interpret.** Calibration must meet the point limits. Test recall must meet its one-sided 95% exact lower bound requirement and the false-call upper bound must stay within budget. Both stages gate warm read, decode and scoring p95. At default limits, even perfect test predictions require 29 independent defective and 59 independent good observations. Multiple views of one part invalidate simple independent-image inference. IMAGE_LIMITS_MET covers image decisions only. Set separate localization, repeatability and line timing requirements. Neither study outcome exports a production runner.

## Reproduce the public datasets

Obtain the [VisA images](https://registry.opendata.aws/visa/) and [official split file](https://github.com/amazon-science/spot-diff/blob/main/split_csv/1cls.csv). Use the folder containing the category directories. Replace pcb1 with pcb2, pcb3, pcb4 or capsules for other studies.

```sh
python tools/prepare_visa.py /path/to/VisA /path/to/spot-diff/split_csv/1cls.csv pcb1 data/pcb1
python tools/prepare_masks.py data/pcb1 /path/to/VisA data/labels-pcb1
```

For tiles use the [pinned exp3 preparation](benchmarks.md#magnetic-tiles--a-held-export) through the image preparation command, then run `python tools/prepare_masks.py data/tiles ../tiles data/labels-tiles`. Repeat step 3 with the corresponding data and label directories. See the [protocol and environment](../benchmarks/dense-v1/README.md) before comparing results.
