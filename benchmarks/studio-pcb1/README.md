# Studio lead inspection on VisA PCB1

**HOLD for whole-board inspection.** This experiment asks what happens if a single pin-region detector is applied to all images from an existing PCB1 test split. There is no ground-truth label for “pin defect” in this analysis. The counts below use whole-board labels. They cannot establish pin-specific recall.

| Configuration | Defective → REVIEW | Defective → CLEAR | Defective → ERROR | Good → CLEAR | Good → REVIEW | Good → ERROR | Defects with any mask overlap |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Initial fixed orientation](v1/test.csv) | 11 | 31 | 8 | 15 | 1 | 34 | 10 |
| [Fixed orientation, current code](fixed/test.csv) | 11 | 31 | 8 | 15 | 1 | 34 | 10 |
| [Optional half-turn search](half-turn/test.csv) | 11 | 31 | 8 | 36 | 3 | 11 | 10 |

There were 50 good and 50 defective images in each run. All 100 rows are retained, including alignment errors. The fixed setup sent **11/50 defective images** for review. One of those predictions had no pixel overlap with the annotation. The half-turn option reduced total errors from 42 to 19 while increasing good-image reviews from one to three. It did not improve the defective-image count. Accepting inverted loading can mask an orientation defect, so the setting defaults to off.

## Protocol

Use a single fitting reference `0687.JPG` and a rectangular lead ROI starting at (443, 763) with size 440 × 174 px. Use threshold 65, minimum area 135 px and radius 6 px. These settings were exercised on five anomalous and three normal validation images before the browser evaluation. The test cohort is the project's [previously examined split](../open-data-2026-12-20/overhaul/visa/pcb1/source_manifest.csv). Adding the optional half-turn search followed observation of the initial failures. All runs are exploratory. Neither the test set nor the follow-up comparison establishes independent generalization.

The [fixed summary](fixed/summary.json) and [half-turn summary](half-turn/summary.json) record the actual engine digest, settings and browser version. [Initial results](v1/summary.json) preserve the earlier measurements before the switch was introduced. The reference and all test input images are identified by the source manifest. No public test photographs are needed in the repository.

## Reproduction

Obtain the [VisA archive](https://registry.opendata.aws/visa/) and extract the directory containing `pcb1/`. Use a virtual environment with Playwright and a working Chromium sandbox.

```sh
python -m pip install "playwright>=1.50,<2"
python -m playwright install chromium
python tools/studio_evaluate.py /path/to/VisA --out runs/fixed
python tools/studio_evaluate.py /path/to/VisA --half-turn --out runs/rotated
```

Use `--chrome /path/to/chrome` for a specific installed browser. The evaluator verifies input image hashes, supplies local files through intercepted browser requests, runs the same JavaScript detector, and saves each decision, error and overlap. Browser decoders and versions may differ. Consult the [method guide](../../docs/studio.md) and [VisA attribution](../../NOTICE.md).
