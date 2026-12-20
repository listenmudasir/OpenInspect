# Methods and decision rules

[Search implementation](../openinspect/search.py) · [Scoring implementation](../openinspect/runtime.py)

OpenInspect compares six normal-only classical scorers, a supervised classical spatial-texture classifier, and optionally the [ONNX encoder](learned.md). Input intensity ranges from 0 to 255. Higher scores indicate a stronger anomaly; none are defect probabilities.

## Reference and scoring

The fixed-view reference is the pixelwise median of up to 64 fit captures sampled without replacement with seed 512. Paired studies use each image's own template. The six normal-only methods return their maximum response in the selected region. The supervised classifier returns a class-balanced ridge score and a contribution map; its peak is indicative evidence, not a defect localization.

| Method | Scoring rule | Main limitation |
| --- | --- | --- |
| Edge tolerance | Compare the intensity to the template minimum and maximum in a 7 × 7 neighborhood. Average the excess over a 5 × 5 window with zero padding. | Can hide changes within three pixels of an edge. |
| Smoothed difference | Absolute image–reference difference with a 9 × 9 Gaussian filter, σ = 2 px. | Sensitive to lighting changes. |
| Binary core | Split capture and reference at the same intensity (default 127). Apply a Euclidean distance transform to disagreement pixels. | Requires a meaningful black–white split. |
| Variation map | Estimate local residual mean and standard deviation on good fit samples. Average absolute standardized residuals over 7 × 7, adding 25 to variance before taking the square root. | Poor registration inflates variation. |
| Patch memory | Resample to 160 × 160. Compute 12 local intensity, gradient and residual features per patch. Standardize using fit data and average the three nearest distances to a bank of up to 1,024 descriptors. | Tiny defects may disappear in resampling. |
| Dark spot | For radii 4, 8, 12, 18 and 25 pixels, measure how far a smoothed center falls below its darkest neighbor among eight directions. | Targets dark compact marks. |
| Supervised spatial texture | Extract 12 handcrafted features on a 19 × 19 patch grid. Pool means and 90th percentiles in an 8 × 8 spatial grid, add global quantiles, then fit a class-balanced ridge classifier. | Requires labeled defects representative of the intended product and defect families; not transferable without retraining and validation. |

Set `--binary-cutoff` or **Binary cutoff** in Studio to an integer from 0 to 254. Pixels above it are foreground. Choose the split from the imaging setup or fit data before validation. The setting is saved in the recipe and is distinct from the learned distance threshold. A single isolated mismatch scores 1 and clears only when the distance threshold is at least 1. Check this explicitly on representative noise. A global intensity split may be meaningless on shaded grayscale surfaces.

The patch and spot methods score the capture alone. The paired study still requires a reference for every capture to keep the input contract consistent.

### Supervised support and calibration

When at least six independent groups per label are present in validation, sort
each label's groups by SHA-256 of
`openinspect-classical-support-v1:<group>`. The first half becomes supervised
support; the remainder is reserved for candidate ranking and threshold
calibration. Up to 128 distinct known-good fit groups also contribute to the
classifier. Group membership is never split. The support examples are recorded
in `support.csv`; classifier parameters are included in an exported recipe.
If the group counts are too small, the supervised candidate is reported as
skipped and the other methods use all validation examples.

This changes the validation role: support images train the supervised
classifier, while calibration images estimate its operating threshold. Neither
subset is an independent test. A fresh, untouched test set is still required
for an independent performance claim.

## Locking and qualification

For each candidate, flag scores strictly greater than the threshold. Permit at most `floor(max_false × good_count)` validation false calls. Start with the lowest good-image score cutoff that meets this bound. Raise it to the highest observed good score that preserves validation recall, reducing false calls where possible. If any defect remains detected, place the final cutoff halfway between that good score and the weakest detected defect. No validation decision changes in this step. If no defect is detected, use the maximum good score. Equal scores receive the same decision.

For example, validation good scores of 2 and 4 and defect scores of 10 and 12 give a threshold of 7 at zero allowed false calls. A new good score of 4.1 then clears. This margin can also hide a weak defect, as the [tile study](benchmarks.md#magnetic-tiles--a-held-export) illustrates.

Rank candidates meeting the empirical validation limits first. Break ties by higher recall, then lower false-call rate, then fixed order (edge tolerance, binary core, smoothed difference, variation map, patch memory, dark spot, supervised spatial texture, deep patch memory). Latency only determines validation eligibility. Write `locked.json` before computing test scores. Only the selected method is tested. When validation fails, the highest ranked diagnostic result cannot be exported even if it passes on test.

- **Recall** = flagged defective images / all defective images.
- **False-call rate** = flagged good images / all good images.
- **Confidence gate** = one-sided 95% exact Clopper–Pearson lower bound for test recall and upper bound for test false calls. Both bounds must meet their configured targets before export.
- **Score p95** (`p95_ms`) measures evaluation alone after one warm-up per method and split.
- **Read + score p95** (`read_and_score_p95_ms`) controls the latency gate. Each candidate rereads and decodes the capture and any paired template. The percentile uses per-image totals. It excludes camera acquisition, process startup, output and communication. The OS may cache files.

A heatmap is scaled to its own maximum for visualization. The marker locates one peak. It does not measure the defect area or identify every instance. The displayed rates are empirical; the test confidence bounds additionally gate export. They treat images as independent and are not part-level evidence when physical identities are unavailable. Hardware load can change eligibility near the latency limit. With unchanged eligibility and scores, timing noise cannot reorder candidates.

[Return to the project](../README.md)
