# Classical detector overhaul rerun — 2026-12-20

This is a post-overhaul comparative evaluation of the same public-data cohorts
recorded in the [pre-overhaul report](../README.md). OpenInspect adds a
supervised classical spatial-texture classifier; it uses handcrafted local
intensity, edge and texture descriptors with a class-balanced ridge model.
There is no deep-learning model or cloud inference in this change.

The qualification gates remained 90% image recall, at most 5% false calls and
25 ms p95 read/decode/score. **Every rerun remains HOLD. No runner was
exported.** The new method materially improved PCB detection, but it did not
meet all gates across any PCB category.

## Results

Failure percentage is the fraction of defective images missed.

| Dataset | Selected method | Defects detected | Missed / failure | Good images flagged | Read + score p95 | Result |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| VisA PCB1 | Supervised spatial texture | 46/50 (92.0%) | 4/50 (8.0%) | 8/50 (16.0%) | 24.84 ms | HOLD |
| VisA PCB2 | Supervised spatial texture | 36/50 (72.0%) | 14/50 (28.0%) | 0/50 (0.0%) | 24.20 ms | HOLD |
| VisA PCB3 | Supervised spatial texture | 28/50 (56.0%) | 22/50 (44.0%) | 1/51 (2.0%) | 22.28 ms | HOLD |
| VisA PCB4 | Supervised spatial texture | 44/50 (88.0%) | 6/50 (12.0%) | 3/51 (5.9%) | 22.08 ms | HOLD |
| Magnetic Tile | Variation map | 5/34 (14.7%) | 29/34 (85.3%) | 5/47 (10.6%) | 1.68 ms | HOLD |
| DeepPCB | — | Not evaluated | N/A — blocked | — | — | BLOCKED |

Across the four separately fitted VisA category models, 154/200 defective
images were detected (77.0%); 12/202 good images were flagged (5.9%). This is
descriptive pooling, not performance from one universal model. PCB1 met the
recall gate but exceeded the false-call limit. PCB2 and PCB3 missed the recall
gate. PCB4 missed both recall and false-call gates. The software latency gate
was met, although PCB1's 24.84 ms result has almost no margin.

The tile result improved from the prior 2/34 detections to 5/34, but still
missed 29 defects and exceeded the false-call limit. The method-selection and
validation protocol also changed, so this is not a controlled ablation that
attributes the difference solely to the new classifier.

## Statistical qualification check

The locked-test export gate now also requires a one-sided 95% exact
Clopper–Pearson lower bound of at least 90% recall and upper bound of at most
5% false calls. Applying it to the archived image counts gives:

| Dataset | Recall lower bound | False-call upper bound | Confidence gate |
| --- | ---: | ---: | --- |
| VisA PCB1 | 82.6% | 27.0% | HOLD |
| VisA PCB2 | 59.7% | 5.8% | HOLD |
| VisA PCB3 | 43.4% | 9.0% | HOLD |
| VisA PCB4 | 77.7% | 14.5% | HOLD |
| Magnetic Tile | 6.0% | 21.1% | HOLD |

These are image-level intervals calculated from the saved test counts. VisA
source images are not retained locally, so its intervals are a statistical
recheck of the archived counts, not a new detector run. The public datasets
do not establish independent physical-part counts; these bounds are not
production qualification.

## Training and evaluation protocol

- The six existing normal-only methods remain candidates. A seventh,
  supervised classical candidate uses 12 handcrafted features on a 19 × 19
  grid, pooled into an 8 × 8 spatial grid with global quantiles.
- For each label, validation groups are sorted by SHA-256 of
  `openinspect-classical-support-v1:<group>`. The first half trains the
  classifier; the remainder is reserved for candidate ranking and threshold
  calibration. Groups are kept intact.
- Up to 128 distinct known-good fit groups also train the classifier. For each
  VisA category this produced 128 fit normals plus 25 validation normals and
  25 validation defects for support; the remaining 25 good and 25 defective
  validation images were used for calibration.
- Thresholds and method selection use calibration only. The test split is
  scored once after the recipe is locked. Per-image support and score records,
  split manifests, source-file hashes, locked settings and raw JSON results
  are retained under the dataset directories.
- The test cohorts are the same ones already scored in the pre-overhaul
  evaluation. The new model was not fit or thresholded on test scores, but
  these are retrospective comparisons—not new, blind or independent
  validation.
- The VisA source archive remains outside the repository. Its category
  metadata and source-image hashes are retained; generated HTML previews that
  embed source images are deliberately excluded.

## Reproduction and environment

The prepared VisA inputs can be regenerated with the documented CC BY 4.0
source and split CSV:

```sh
python tools/prepare_visa.py /path/to/VisA \
  /path/to/spot-diff/split_csv/1cls.csv pcb1 /path/to/prepared/pcb1
python -m openinspect /path/to/prepared/pcb1 \
  --out /path/to/results/visa/pcb1 \
  --min-recall 0.90 --max-false 0.05 --max-ms 25
```

Repeat for `pcb2`, `pcb3` and `pcb4`. The tile run used
`python -m openinspect data/tiles --out /path/to/results/tiles`
with the same limits. The DeepPCB attempt used `data/deeppcb` and stopped at
the input guard before creating output.

Recorded host: Python 3.10.12, Linux x86-64, Intel Core i9-10900E, NumPy 2.2.6,
OpenCV 5.0.0, one OpenCV thread. These are software timings on one host, not
camera acquisition, line-cycle or controller latency.

## DeepPCB block

The re-attempt stopped at `fit/good/77000005_0_0.png` with `Saturated frame`.
The image has 102,306/102,400 pixels at or above 247 (99.908%). The output
directory was not created. No detector metrics were generated; the exposure
guard was not bypassed and no samples were dropped.

## Interpretation

The overhaul improves VisA PCB detection substantially over the previous
normal-only recipes, but PCB recall ranges from 56% to 92%, false calls fail
on three categories, and the tile benchmark remains poor. This is not
industrial generalization or production readiness. The public image splits
cannot establish physical-part separation, camera variation, defect-family
coverage, localization quality or factory performance. A future generalization
claim needs a new, untouched, physically grouped holdout and representative
factory captures.
