# Methods and decision rules

[Search implementation](../openinspect/search.py) · [Scoring implementation](../openinspect/runtime.py)

OpenInspect selects among six predefined scoring methods. Input intensity ranges from 0 to 255. Higher values of each score indicate a stronger anomaly. Scores are method-specific and are not defect probabilities.

## Reference and scoring

The fixed-view reference is the pixelwise median of up to 64 fit captures sampled without replacement with seed 512. Paired studies use each image's own template. All methods return the maximum response in the selected region and its original image coordinates.

| Method | Scoring rule | Main limitation |
| --- | --- | --- |
| Edge tolerance | Compare the intensity to the template minimum and maximum in a 7 × 7 neighborhood. Average the excess over a 5 × 5 window with zero padding. | Can hide changes within three pixels of an edge. |
| Smoothed difference | Absolute image–reference difference with a 9 × 9 Gaussian filter, σ = 2 px. | Sensitive to lighting changes. |
| Binary core | Binarize at 127. Apply a Euclidean distance transform to disagreement pixels. | Requires a meaningful black–white split. |
| Variation map | Estimate local residual mean and standard deviation on good fit samples. Average absolute standardized residuals over 7 × 7, adding 25 to variance before taking the square root. | Poor registration inflates variation. |
| Patch memory | Resample to 160 × 160. Compute 12 local intensity, gradient and residual features per patch. Standardize using fit data and average the three nearest distances to a bank of up to 1,024 descriptors. | Tiny defects may disappear in resampling. |
| Dark spot | For radii 4, 8, 12, 18 and 25 pixels, measure how far a smoothed center falls below its darkest neighbor among eight directions. | Targets dark compact marks. |

The patch and spot methods score the capture alone. The paired study still requires a reference for every capture to keep the input contract consistent.

## Locking and qualification

For each candidate, flag scores strictly greater than the threshold. Permit at most `floor(max_false × good_count)` validation false calls. Start with the lowest good-image score cutoff that meets this bound. Raise it to the highest observed good score that preserves validation recall, reducing false calls where possible. Equal scores receive the same decision.

Rank candidates meeting all limits first. Break ties by higher recall, lower false-call rate, lower p95 and finally method ID. Write `locked.json` before computing test scores. Only the selected method is tested. When validation fails, the highest ranked diagnostic result cannot be exported even if it passes on test.

- **Recall** = flagged defective images / all defective images.
- **False-call rate** = flagged good images / all good images.
- **p95** = 95th percentile of single-image scoring times on the current machine. One warm-up is excluded. File I/O, image acquisition, display and communication are outside this measurement.

A heatmap is scaled to its own maximum for visualization. The marker locates one peak. It does not measure the defect area or identify every instance. Reported limits are empirical. Hardware load can affect scoring times and tie breaks.

[Return to the project](../README.md)
