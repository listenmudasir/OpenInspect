# Open-dataset evaluation record — 2026-12-20

This page preserves the initial, pre-overhaul baseline. These are exploratory
software evaluations, not industrial validation. The
[post-overhaul comparative rerun](overhaul/README.md) is the latest result.
Reports preserve unsuccessful outcomes. No prepared sample was removed to
obtain a pass. Dataset preparation excludes flat and duplicate captures;
reported counts refer to the prepared cohort, not every upstream file.

## Pre-overhaul baseline

| Dataset | Current run | Result |
| --- | --- | --- |
| VisA PCB1–PCB4 | Fresh one-class evaluations before the detector overhaul | **HOLD in all four** — pooled test recall 56/200 (28.0%); 19/202 good images flagged. |
| Magnetic Tile surface defects | Pre-overhaul inspection pipeline | **HOLD** — test recall 2/34 (5.9%); false calls 3/47 (6.4%). |
| DeepPCB | Pre-overhaul pipeline attempt | **BLOCKED** — the exposure guard rejected the fitting capture; no detector metrics were produced. |

## Latest post-overhaul result

The supervised classical detector raises pooled VisA PCB recall to 154/200
(77.0%); 12/202 good images were flagged. All four VisA category runs and the
Magnetic Tile rerun still fail qualification. Rechecking the archived counts
with the current one-sided 95% exact confidence gates also leaves every
measured category on HOLD. DeepPCB remains blocked by the existing exposure
guard. See the [complete rerun report](overhaul/README.md).

### Magnetic Tile

Source: [authors' dataset repository](https://github.com/abin24/Magnetic-tile-defect-datasets.),
revision `cc4eb530b57b9cb7225bf76023873043ffd50655`. Consult the authors for
reuse terms. The original source images are not copied into this report.

The existing preparation script produces 70 good fitting images, 40 good and
32 defective validation images, and 47 good and 34 defective test images. It
resizes source images to 320 × 240, distorting their aspect ratio. Physical
part identity is unavailable; the split is by image. This dataset was explored
previously during development, so the test set is not a pristine, never-seen
industrial holdout. The test data is also used only at the locked evaluation
stage for this run; threshold selection uses validation.

Command:

```sh
python -m openinspect data/tiles --out benchmarks/open-data-2026-12-20/tiles
```

Default qualification limits were 90% recall, at most 5% false calls and
25 ms p95 read/decode/score time. Validation selected Binary core at threshold
`35.37674331665039` (recall 6/32 = 18.8%; false calls 1/40 = 2.5%). On test it
detected **2/34 defective images** and flagged **3/47 good images**: recall
5.9%, false-call rate 6.4%. Test p95 scoring was 0.61 ms and p95 read/decode/
score was 1.66 ms. It failed recall and false-call gates and correctly
produced no runner export. Low latency does not compensate for poor detection.

The result, locked threshold, image manifest, per-image validation/test scores
and report are retained in [`tiles/`](tiles/). Metrics are image-level, not
defect-level; no localization quality or family recall is established.

### DeepPCB

Source: [authors' dataset repository](https://github.com/tangsanli5201/DeepPCB),
revision `08e98c4db5922613fb97176eb3d6497d48260cb1`. The upstream authors
specify research use; check the original terms. Current prepared split sizes
are 65 good fit, 141 good + 420 defective validation, and 88 good + 299
defective test crops.

Command attempted:

```sh
python -m openinspect data/deeppcb --out benchmarks/open-data-2026-12-20/pcb
```

The current guard stopped at `fit/good/77000005_0_0.png`: 99.908% of pixels
were at or above 247, triggering `Saturated frame`. This is a **blocked
evaluation**, not a detector miss rate, and the evidence does not establish
that the original camera image was overexposed. No candidate pipeline or
test-set score was produced. The exact rejection is recorded in
[`pcb-input-check.json`](pcb-input-check.json).

The repository's earlier DeepPCB benchmark is preserved at
[`../pcb/results.json`](../pcb/results.json), but it predates the current
exposure guard and is not a fresh result for this code. Its 283/299 defect
images detected and 2/88 good images flagged must remain labeled historical.

### VisA PCBs

The [VisA PCB1–PCB4 report](visa/README.md) records four fresh OpenInspect
evaluations using Amazon's VisA dataset, released under CC BY 4.0 with
attribution required. The 1.84 GB source archive was kept outside the
repository; no source imagery is included here.

Each category was fitted independently on the official training-normal
images. The official test rows were deterministically split by label into
validation and locked test halves because the official 1-class split has no
separate validation partition. Thresholds used validation only. The test
subsets contain 50 anomaly images per category and 50–51 normal images.
Physical part identity is unavailable.

| Category | Selected method | Test recall | False calls on good | Read + score p95 | Status |
| --- | --- | ---: | ---: | ---: | --- |
| PCB1 | Smoothed difference | 19/50 (38.0%) | 9/50 (18.0%) | 18.97 ms | HOLD |
| PCB2 | Edge tolerance | 10/50 (20.0%) | 3/50 (6.0%) | 18.73 ms | HOLD |
| PCB3 | Binary core | 9/50 (18.0%) | 2/51 (3.9%) | 18.52 ms | HOLD |
| PCB4 | Binary core | 18/50 (36.0%) | 5/51 (9.8%) | 18.52 ms | HOLD |

All four fail the 90% recall requirement; three also exceed the 5% false-call
limit. Faster scoring does not make these recipes acceptable. The evaluation
is image-level and is not an official VisA leaderboard comparison.

## Execution environment and interpretation

- OpenInspect package version: `0.2.0`; detector and search modules from base
  commit `ee9c808`.
- Python 3.10.12; Linux x86-64; Intel Core i9-10900E CPU; NumPy 2.2.6;
  OpenCV 5.0.0; one OpenCV thread.
- The fresh tile run used the repository's existing image-level split and
  pipeline. Its prior development exposure and lack of physical-part grouping
  limit claims about generalization.
- No confidence intervals, camera variability, line-speed, lighting-shift,
  production latency, or independent factory performance were measured.

## Conclusion

These results do **not** support an industrial-generalization claim. The tile
result is a clear failure for this setup. DeepPCB is currently unevaluable
through the production qualification path until the acquisition guard is
reviewed with dataset provenance and a defensible policy. Do not bypass the
guard or drop rejected samples merely to produce a passing score. Future work
must predeclare an appropriate input policy, preserve all sample identities,
and report any diagnostic-only analysis separately from deployable
qualification.
