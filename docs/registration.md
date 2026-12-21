# Register captures against two or more marks

Use this CLI workflow when a planar part moves slightly in the image. Registration is opt-in. The default CLI, Studio and the starter ZIP require prealigned images. The runner only estimates rigid translation and small in-plane rotation. Changes in magnification, perspective, part deformation or camera calibration require a separate investigation.

## Reproduce a registered study

From the repository root after the [quick start](../README.md#quick-start), use the upper-left and lower-right holes as marks and inspect the central contact field.

```sh
python tools/connectors.py data/registration
python -m openinspect data/registration --out runs/registered \
  --fiducial 23 30 40 40 --fiducial 449 238 40 40 \
  --roi 70 75 370 160 --max-shift 8 --min-quality 0.85
```

[Measured results](../benchmarks/registered/results.json) · [Per-image alignment and score](../benchmarks/registered/test.csv) · [Locked configuration](../benchmarks/registered/locked.json)

**Expect HOLD and exit 2.** Open `runs/registered/index.html`. The registered run flagged 48 of 48 synthetic defects and cleared all 48 good images. The one-sided 95% upper bound on false calls is 6.05%, above the 5% limit. The archived study exported under the earlier rule. Current code withholds the runner. For a replayable example, use the [separate packaging study](benchmarks.md#connector-fixture--software-regression). This example uses a smaller inspection region than the full-frame demo, so their difference cannot isolate the effect of alignment.

## Define the coordinate system

1. Inspect the first file in lexical order under `fit/good`. Its geometry defines the reference frame. Each rectangle uses `X Y WIDTH HEIGHT` in pixels from the upper left. Paired templates must already use this coordinate frame.
2. Choose at least two non-overlapping, high-contrast marks at least 8 × 8 pixels each. Spread them across the part. Use features that move with the part, outside expected defects. Repeated patterns and stationary background marks can give plausible but wrong matches.
3. Leave room around the ROI for motion. No padding or extrapolation is allowed. A capture may differ from the anchor's width or height by up to `--max-shift` pixels per dimension if the ROI remains visible. The runner does not resize captures.
4. Select correlation and motion limits on development captures. Include missing parts, occluded marks, glare, allowed motion and deliberately displaced parts. Freeze the settings before testing.

## Acceptance rules

The engine extracts the mark templates from the first good fit frame. Each fit, validation, test and runtime image follows the same matching procedure. It smooths each patch with a 5 × 5 Gaussian and uses [normalized correlation](https://docs.opencv.org/4.x/de/da9/tutorial_template_matching.html) within a local search window. A one-pixel guard around the search detects peaks just beyond the limit.

| Check | Required result |
| --- | --- |
| Mark displacement | At most 8 px per axis by default, configurable from 1 to 128 |
| Weakest mark correlation | At least 0.85 by default, configurable in (0, 1] |
| Competing peak beyond the 7 × 7 peak neighborhood | More than 0.05 below the winning score |
| Rigid fit | At most 1° absolute rotation and 1 px maximum mark residual |
| Coverage | Every transformed ROI corner lies within the capture |

A failed check aborts a study without an export. At inference it produces **ERROR**. Correlation measures similarity, not the probability of correct placement. Test each optical setup independently.

The rigid fit maps reference points to capture points using rotation followed by translation. The aligned crop uses bilinear sampling. The score time includes registration. The CSV reports `alignment_quality`, `dx`, `dy`, `rotation_deg` and `residual_px`. Runner JSON groups the translation as `shift_xy`. Positive angles turn clockwise in image coordinates. `peak_xy` is in the reference frame. `capture_peak_xy` locates the same peak in the original capture and drives the overlay.

The export includes the mark pixels. Apply the same access controls as for the part reference. See the [failure handling contract](deployment.md#failure-handling).
