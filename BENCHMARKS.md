# OpenInspect benchmark audit

## Registered good-only inspection

[Four VisA products](benchmarks/teach-v1/README.md) · [Cutoffs and operating points](benchmarks/teach-v1/scores.md) · [Physical trial procedure](docs/teach.md#physical-pcb-shadow-trial)

Run `python -m tools.teach_benchmark` to check three registered responses per product on the same 402 PCB captures as the dense study. Errors receive no detection credit.

## Dense CPU comparison

[Six studies and two annotated PCB examples](benchmarks/dense-v1/README.md) · [All 1,689 method decisions summarized](benchmarks/dense-v1/scorecard.md) · [Reproduction](docs/localize.md)

Run `python -m tools.dense_benchmarks` to audit the three methods on 563 images. The dense studies reuse several earlier cohorts. Keep their results separate from the recipe study counts below.

## Recipe studies

[Explore the scores](https://listenmudasir.github.io/OpenInspect/explore.html) · [Reproduce the studies](docs/benchmarks.md) · [Splits and sources](benchmarks/open-data-2026-12-20/README.md)

On 21 December 2026 we repeated the eleven image studies recorded at [448fe5a](https://github.com/listenmudasir/OpenInspect/tree/448fe5a), using historical code where indicated. All 1,464 test records matched on filename, label and decision. Multiple studies share images. The count measures reproducibility across runs, not the number of independent manufactured parts.

**Only the separate synthetic packaging check meets today's export rule.** Each study requires validation acceptance, a recall lower bound of at least 90%, a false-call upper bound of at most 5% and a read/decode/score p95 of at most 25 ms. Bounds are one-sided 95% Clopper–Pearson limits, independently checked with SciPy beta quantiles. Times below are milliseconds. The explorer displays the original CSV timings.

| Study | Detected | Good flagged | Recall lower (%) | False-call upper (%) | Saved p95 | Rerun p95 | Matched | Current result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| [Registered connectors](https://github.com/listenmudasir/OpenInspect/blob/448fe5a/benchmarks/registered/test.csv) | 48/48 | 0/48 | 93.95 | 6.05 | 4.43 | 4.53 | 96/96 | HOLD |
| [DeepPCB historical](https://github.com/listenmudasir/OpenInspect/blob/448fe5a/benchmarks/pcb/test.csv) | 283/299 | 2/88 | 91.99 | 6.98 | 2.09 | 2.07 | 387/387 | Blocked on current code |
| [Tiles learned](https://github.com/listenmudasir/OpenInspect/blob/448fe5a/benchmarks/tiles-learned/test.csv) | 17/34 | 6/47 | 34.89 | 23.65 | 29.11 | 35.81 | 81/81 | HOLD |
| [Tiles binary](https://github.com/listenmudasir/OpenInspect/blob/448fe5a/benchmarks/tiles/test.csv) | 2/34 | 3/47 | 1.06 | 15.68 | 1.59 | 1.73 | 81/81 | HOLD |
| [Tiles variation](https://github.com/listenmudasir/OpenInspect/blob/448fe5a/benchmarks/open-data-2026-12-20/overhaul/tiles/test.csv) | 5/34 | 5/47 | 5.98 | 21.08 | 1.68 | 1.96 | 81/81 | HOLD |
| [VisA PCB1](https://github.com/listenmudasir/OpenInspect/blob/448fe5a/benchmarks/open-data-2026-12-20/overhaul/visa/pcb1/test.csv) | 46/50 | 8/50 | 82.62 | 27.02 | 24.84 | 22.62 | 100/100 | HOLD |
| [VisA PCB2](https://github.com/listenmudasir/OpenInspect/blob/448fe5a/benchmarks/open-data-2026-12-20/overhaul/visa/pcb2/test.csv) | 36/50 | 0/50 | 59.74 | 5.82 | 24.20 | 26.13 | 100/100 | HOLD |
| [VisA PCB3](https://github.com/listenmudasir/OpenInspect/blob/448fe5a/benchmarks/open-data-2026-12-20/overhaul/visa/pcb3/test.csv) | 28/50 | 1/51 | 43.43 | 8.97 | 22.28 | 19.72 | 101/101 | HOLD |
| [VisA PCB4](https://github.com/listenmudasir/OpenInspect/blob/448fe5a/benchmarks/open-data-2026-12-20/overhaul/visa/pcb4/test.csv) | 44/50 | 3/51 | 77.68 | 14.51 | 22.08 | 22.04 | 101/101 | HOLD |
| [Small connectors](https://github.com/listenmudasir/OpenInspect/blob/448fe5a/benchmarks/connectors-held/test.csv) | 48/48 | 0/48 | 93.95 | 6.05 | 2.87 | 3.68 | 96/96 | HOLD |
| [Packaging connectors](https://github.com/listenmudasir/OpenInspect/blob/448fe5a/docs/test.csv) | 120/120 | 0/120 | 97.53 | 2.47 | 3.47 | 2.78 | 240/240 | QUALIFIED |

The [browser lead detector experiment](benchmarks/studio-pcb1/README.md) uses a different method and reports alignment errors explicitly. Its 100-image results are separate from the Python replay totals.

## What changed on replay

- **Connectors.** Zero false calls among 48 good captures still permits a 6.05% upper bound. With zero false calls it takes at least 59 independent good examples to reach the 5% limit. The registered study exported under an earlier rule. The published packaging archive reproduced all 240 decisions and peaks on a separate synthetic test cohort.
- **DeepPCB.** [7bbe60b](https://github.com/listenmudasir/OpenInspect/tree/7bbe60b) reproduced 387 decisions and peaks. The 283 detected peaks fell inside labeled boxes. Sixteen defective crops cleared. The archived result fails today's false-call bound. Current code stops even earlier on a [saturated fitting crop](docs/benchmarks.md#deeppcb--paired-inspection), so it produces no test scores.
- **Magnetic tiles.** The binary baseline used `f4c706a`. The learned run used `d6743d1` with the recorded encoder digest. It missed 17/34 defects. [Only three of its 17 detections peaked inside a defect mask](docs/learned.md#where-did-the-detector-respond).
- **VisA.** All 4,416 prepared files matched the recorded hashes. The four models together detected 154/200 defective images and flagged 12/202 good images. PCB2 crossed the latency limit on replay. None of the four met the statistical requirements.

The rerun used Python 3.10, NumPy 2.2.6 and OpenCV 4.12 on a Core i9-10900E. The original VisA overhaul used OpenCV 5.0. Timing depends on the host, libraries and file cache. These measurements exclude camera and controller latency. Ground truth and dataset preparation were held fixed. The [nine-site PCB assembly experiment](docs/pcba.md) has its own protocol and does not contribute to this table.

## Check the archived scores locally

After [installation](README.md#quick-start), run `python -m tools.audit_benchmarks` from the checkout. It checks selected validation and test records, recomputes decisions and metrics, applies the current export rule and checks the published explorer data for drift. This command needs no source images. It cannot establish that the saved scores came from a particular model or verify the labels. For detector reruns use the linked study protocols.

## Historical detector revision

The original evaluation records identify the camera integration as
`ee9c808`. That change was later combined with the qualification update.
The detector, search, data loading and CLI files used in that evaluation
are identical to those in [44571fc](https://github.com/listenmudasir/OpenInspect/tree/44571fc/openinspect).
