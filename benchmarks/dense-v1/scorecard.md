# Locked operating points

[Evaluation protocol and interpretation](README.md) · [Run on your own data](../../docs/localize.md)

Every row uses the cutoff set on calibration data. Test false-call rates can exceed the calibration budget. Point hits count flagged images with the highest response inside a nonempty annotation. IoU averages over all annotated defects, including misses. Times are archived p95 read, decode and score measurements in milliseconds.

| Set | Method | Defects flagged | Good flagged | AUROC | Point hits | Mean IoU | p95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [pcb1](pcb1/test.csv) | [classical](pcb1/results.json) | 46/50 | 8/50 | 0.936 | 2/50 | — | 19.38 |
| [pcb1](pcb1/test.csv) | [memory](pcb1/results.json) | 21/50 | 3/50 | 0.864 | 7/50 | 0.077 | 35.04 |
| [pcb1](pcb1/test.csv) | [masked](pcb1/results.json) | 40/50 | 2/50 | 0.954 | 20/50 | 0.102 | 30.38 |
| [pcb2](pcb2/test.csv) | [classical](pcb2/results.json) | 36/50 | 0/50 | 0.936 | 0/50 | — | 20.74 |
| [pcb2](pcb2/test.csv) | [memory](pcb2/results.json) | 17/50 | 6/50 | 0.654 | 5/50 | 0.043 | 35.27 |
| [pcb2](pcb2/test.csv) | [masked](pcb2/results.json) | 18/50 | 2/50 | 0.872 | 10/50 | 0.058 | 31.45 |
| [pcb3](pcb3/test.csv) | [classical](pcb3/results.json) | 28/50 | 1/51 | 0.947 | 0/50 | — | 16.72 |
| [pcb3](pcb3/test.csv) | [memory](pcb3/results.json) | 16/50 | 4/51 | 0.736 | 7/50 | 0.045 | 28.75 |
| [pcb3](pcb3/test.csv) | [masked](pcb3/results.json) | 11/50 | 4/51 | 0.729 | 6/50 | 0.017 | 24.43 |
| [pcb4](pcb4/test.csv) | [classical](pcb4/results.json) | 44/50 | 3/51 | 0.973 | 17/50 | — | 18.33 |
| [pcb4](pcb4/test.csv) | [memory](pcb4/results.json) | 37/50 | 2/51 | 0.922 | 20/50 | 0.073 | 34.12 |
| [pcb4](pcb4/test.csv) | [masked](pcb4/results.json) | 44/50 | 2/51 | 0.974 | 23/50 | 0.193 | 29.98 |
| [tiles](tiles/test.csv) | [classical](tiles/results.json) | 2/34 | 2/47 | 0.666 | 1/33 | — | 5.85 |
| [tiles](tiles/test.csv) | [memory](tiles/results.json) | 17/34 | 4/47 | 0.815 | 8/33 | 0.054 | 15.73 |
| [tiles](tiles/test.csv) | [masked](tiles/results.json) | 27/34 | 9/47 | 0.854 | 17/33 | 0.124 | 11.37 |
| [capsules](capsules/test.csv) | [classical](capsules/results.json) | 6/50 | 0/30 | 0.851 | 0/50 | — | 18.48 |
| [capsules](capsules/test.csv) | [memory](capsules/results.json) | 11/50 | 0/30 | 0.662 | 2/50 | 0.002 | 32.23 |
| [capsules](capsules/test.csv) | [masked](capsules/results.json) | 23/50 | 0/30 | 0.887 | 14/50 | 0.126 | 28.44 |

## Which defects change hands?

Each pair below uses the same defective test captures. Mask-only and other-only count disagreements. Both and neither count agreements. Higher detection can coexist with more false calls. Inspect both tables before interpreting the difference.

| Set | Other method | Mask-only | Other-only | Both | Neither |
| --- | --- | ---: | ---: | ---: | ---: |
| pcb1 | classical | 3 | 9 | 37 | 1 |
| pcb1 | memory | 22 | 3 | 18 | 7 |
| pcb2 | classical | 3 | 21 | 15 | 11 |
| pcb2 | memory | 10 | 9 | 8 | 23 |
| pcb3 | classical | 3 | 20 | 8 | 19 |
| pcb3 | memory | 3 | 8 | 8 | 31 |
| pcb4 | classical | 6 | 6 | 38 | 0 |
| pcb4 | memory | 13 | 6 | 31 | 0 |
| tiles | classical | 25 | 0 | 2 | 7 |
| tiles | memory | 10 | 0 | 17 | 7 |
| capsules | classical | 18 | 1 | 5 | 26 |
| capsules | memory | 17 | 5 | 6 | 22 |
