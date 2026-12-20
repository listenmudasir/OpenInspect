# Prepare an inspection study

Use a consistent product, camera position and optical setup. Choose an inspection area in which a reviewer can distinguish the target defect. Capture representative acceptable variation across lots, shifts and camera settings.

## Required folders

```text
parts/
  fit/good/
  validation/good/
  validation/defect/
  test/good/
  test/defect/
  groups.csv              optional, recommended
  references/             optional, paired templates only
```

Each leaf folder contains image files directly. Formats include PNG, JPEG, BMP and TIFF. Supply 8-bit images. The default mode requires identical resolution. The engine converts color to grayscale. Supply prealigned captures or use the [fiducial registration CLI](registration.md) for small rigid motions. Color-only defects can disappear during conversion.

- Use **fit** for good examples. A median image is meaningful only when the geometry is consistent.
- Use **validation** to train the supervised classical candidate and calibrate/select methods. Cover every important defect family.
- Reserve **test** before development. If you change a method, a crop or a limit after reviewing test results, use fresh test parts for the next claim.

The software minimum is three examples in each required folder. The supervised candidate needs at least six independent groups per label in validation so support and calibration remain separate; otherwise it is skipped. Small sets only test the workflow. At a 5% false-call budget, 19 good calibration images allow zero observed false calls. A small passing set cannot establish a rare industrial failure rate.

### Preventing overlap

If one object appears in multiple captures, put all of them in one split. Supply a `groups.csv` at the root with one row per input image. Use forward slashes for paths on all platforms.

```csv
image,group
fit/good/board01_view1.png,board01
fit/good/board01_view2.png,board01
validation/good/board21.png,board21
test/defect/board87.png,board87
```

This is an excerpt. A supplied manifest must cover every input path once. OpenInspect rejects exact repeated grayscale captures, a declared group that crosses splits and a reference identical to an input. It cannot detect all near duplicates, wrong IDs or label errors. Group by production lot if the objective is transfer to a new lot.

For the supervised classical candidate, validation groups are deterministically
split per label by SHA-256: one half is training support and the other half is
threshold calibration. All images in a declared group stay together. The
classifier also uses up to 128 distinct known-good fit groups. Its exact
support images are recorded in the run's `support.csv`. The test split is not
used to fit or calibrate the classifier.

### Paired templates

For a changing product pattern, mirror the image paths inside `references/`. For example, `test/defect/J7.png` uses `references/test/defect/J7.png`. Templates must be available independently at inspection time. Never derive them from a defect label or the tested image. The matching templates must be provided at inference as well.

## Start Studio

```sh
python -m openinspect.studio parts --out runs/study01
```

Use `--no-browser` to print the loopback address without opening it. The server reads only the chosen dataset and serves the generated report locally. Do not expose this development server on a public network. Stop with Ctrl+C. A fresh output directory is required for each run.

The optional CLI argument `--roi X Y WIDTH HEIGHT` specifies a rectangle in pixels from the upper-left corner. The smallest supported region is 32 × 32. Check the labels are still correct for that region. A defect elsewhere in the frame will otherwise count as a miss.

[Return to the project](../README.md)
