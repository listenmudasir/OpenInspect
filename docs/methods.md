# Methods and decision rules

[Search implementation](../openinspect/search.py) · [Scoring implementation](../openinspect/runtime.py)

OpenInspect selects among six classical scoring methods. The [optional ONNX encoder](learned.md) adds deep patch memory as the seventh and last tie-break candidate. Input intensity ranges from 0 to 255. Higher values of each score indicate a stronger anomaly. Scores are method-specific and are not defect probabilities.

## Reference and scoring

The fixed-view reference is the pixelwise median of up to 64 fit captures sampled without replacement with seed 512. Paired studies use each image's own template. All methods return the maximum response in the selected region and its original image coordinates.

| Method | Scoring rule | Main limitation |
| --- | --- | --- |
| Edge tolerance | Compare the intensity to the template minimum and maximum in a 7 × 7 neighborhood. Average the excess over a 5 × 5 window with zero padding. | Can hide changes within three pixels of an edge. |
| Smoothed difference | Absolute image–reference difference with a 9 × 9 Gaussian filter, σ = 2 px. | Sensitive to lighting changes. |
| Binary core | Split capture and reference at the same intensity (default 127). Apply a Euclidean distance transform to disagreement pixels. | Requires a meaningful black–white split. |
| Variation map | Estimate local residual mean and standard deviation on good fit samples. Average absolute standardized residuals over 7 × 7, adding 25 to variance before taking the square root. | Poor registration inflates variation. |
| Patch memory | Resample to 160 × 160. Compute 12 local intensity, gradient and residual features per patch. Standardize using fit data and average the three nearest distances to a bank of up to 1,024 descriptors. | Tiny defects may disappear in resampling. |
| Dark spot | For radii 4, 8, 12, 18 and 25 pixels, measure how far a smoothed center falls below its darkest neighbor among eight directions. | Targets dark compact marks. |

Set `--binary-cutoff` or **Binary cutoff** in Studio to an integer from 0 to 254. Pixels above it are foreground. Choose the split from the imaging setup or fit data before validation. The setting is saved in the recipe and is distinct from the learned distance threshold. A single isolated mismatch scores 1 and clears only when the distance threshold is at least 1. Check this explicitly on representative noise. A global intensity split may be meaningless on shaded grayscale surfaces.

The patch and spot methods score the capture alone. The paired study still requires a reference for every capture to keep the input contract consistent.

## Locking and qualification

For each candidate, flag scores strictly greater than the threshold. Permit at most `floor(max_false × good_count)` validation false calls. Start with the lowest good-image score cutoff that meets this bound. Raise it to the highest observed good score that preserves validation recall, reducing false calls where possible. If any defect remains detected, place the final cutoff halfway between that good score and the weakest detected defect. No validation decision changes in this step. If no defect is detected, use the maximum good score. Equal scores receive the same decision.

For example, validation good scores of 2 and 4 and defect scores of 10 and 12 give a threshold of 7 at zero allowed false calls. A new good score of 4.1 then clears. This margin can also hide a weak defect, as the [tile study](benchmarks.md#magnetic-tiles--a-held-export) illustrates.

Rank candidates meeting all limits first. Break ties by higher recall, then lower false-call rate, then fixed order (edge tolerance, binary core, smoothed difference, variation map, patch memory, dark spot). Latency only determines eligibility. Write `locked.json` before computing test scores. Only the selected method is tested. When validation fails, the highest ranked diagnostic result cannot be exported even if it passes on test.

- **Recall** = flagged defective images / all defective images.
- **False-call rate** = flagged good images / all good images.
- **Score p95** (`p95_ms`) measures evaluation alone after one warm-up per method and split.
- **Read + score p95** (`read_and_score_p95_ms`) controls the latency gate. Each candidate rereads and decodes the capture and any paired template. The percentile uses per-image totals. It excludes camera acquisition, process startup, output and communication. The OS may cache files.

A heatmap is scaled to its own maximum for visualization. The marker locates one peak. It does not measure the defect area or identify every instance. Reported limits are empirical. Hardware load can change eligibility near the latency limit. With unchanged eligibility and scores, timing noise cannot reorder candidates.

[Return to the project](../README.md)
