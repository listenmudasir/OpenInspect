# Can good parts alone teach a PCB inspector?

[All 12 results](scores.md) · [Local inspection guide](../../docs/teach.md) · [Implementation](../../openinspect/teach.py) · [Reproduction script](../../tools/teach_benchmark.py)

**On these four products, the multiscale method flagged 113/200 defective images and 6/202 good images.** Single-scale variation flagged 92 and five respectively. The multiscale response caught 32 defects the variation method missed and missed 11 that variation caught. Eleven additional defective images failed registration for both methods. Errors stay in the denominator and get no detection credit. All four products remain **HOLD**.

## What was controlled

For each VisA PCB product use the [existing image split](../open-data-2026-12-20/visa/README.md). Select the first 24 prepared fit images in filename order. Use all 50 validation good images to set the three cutoffs. No defect images or masks enter training or calibration. All methods share the same registration, reference, inspection rectangle and test images. The dataset identifies images. It does not establish independence by physical board, production lot or operator.

1. Preserve aspect ratio and reduce the longer dimension to at most 640 pixels. Select 0° or 180° by template correlation, then refine the rigid pose using ECC at half working resolution. Require initial correlation ≥0.40, orientation gap ≥0.025, rotation within about 5.2° of the selected pose, sufficient coverage and final center correlation ≥0.65. Only when refined quality is below 0.65 can the initial translation rescue a capture, subject to the same quality threshold.
2. Compute OpenCV 8-bit Lab color channels and twice the absolute residual of lightness from its Gaussian blur at σ = 2. For each feature channel, estimate per-location mean and sample variance of box averages over 3, 9 and 21 pixels. Add fixed noise floors in quadrature of 10, 4, 4 and 5 working units respectively.
3. **Difference** uses absolute deviation from mean lightness at scale 9. **Variation** divides that deviation by the regularized standard deviation. **Multiscale** sums squared standardized channel deviations at each scale, smooths the sum over 7 × 7, averages the three scales and takes the square root. Each image score is the highest response inside the reference rectangle. The feature scales and noise floors are engineering choices.
4. Sort normal calibration maxima and use the one-based rank ⌈(n + 1)(1 − α)⌉, with α = 0.05. At n = 50 this is rank 49. Reject undersized calibration sets. Only strictly greater scores trigger review. This rank rule assumes exchangeable normal scores for its marginal interpretation. A particular line or future lot may exceed the target.
5. Freeze the cutoffs before scoring the test images. A point hit requires REVIEW and the original-coordinate peak inside the source mask. All defective images count, including missed, out-of-area and failed captures. Counts describe images, not individual defect instances. The confidence columns show one-sided 95% exact binomial bounds under independence.

## Interpretation

The multiscale method localized 94 of 200 defects by peak. On PCB3 it caught only 11/50. On PCB4 it detected 29/50 with zero observed false calls, yet the false-call upper bound was 5.7%. The [supervised texture classifier](../dense-v1/scorecard.md) previously caught 154/200 with 12/202 good calls using labeled support. That experiment has different inputs and calibration. The comparison here isolates feature choices among three registered statistical methods. It does not establish superiority over commercial AOI, PatchCore or EfficientAD.

The development team previously examined these test sets. A registration regression test showed that a large change could pull ECC away from a valid translation. In an intermediate experiment selecting the higher global correlation on every frame raised the PCB1 calibration cutoff from 6.41 to 8.28 and reduced detections from 39 to 18. Restricting recovery to failed refinements preserved subpixel registration on valid frames. All products were rerun. These are development measurements. Use a fresh cohort for confirmatory evaluation.

The recorded p95 values time decoding, registration and the three responses together, including error paths. They exclude reading bytes, rendering, storage, camera triggering and control. Measurements used a shared Linux Intel Core i9-10900E host with one OpenCV thread. The measured path exceeded the 25 ms objective. Neither real-time operation nor physical line qualification has been demonstrated.

## Reproduce

Prepare the [VisA images and parallel masks](../../docs/localize.md#reproduce-the-public-datasets). From the checkout, repeat the study for each product using a new output path.

```sh
python -m pip install .
python -m tools.teach_benchmark --study data/pcb1 data/labels-pcb1 runs/teach-pcb1
python -m tools.teach_benchmark
```

The final command checks the archived rosters, calibration thresholds, decisions and score table without downloading images. The first study command is needed to verify inference and peak coordinates from original pixels. Timings and floating-point values can vary. The archive provides source hashes, settings, per-image records and mask hashes. See [VisA attribution](../../NOTICE.md).
