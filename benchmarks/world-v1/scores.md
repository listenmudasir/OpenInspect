# Operating points and localization

[Design and limitations](README.md) · [Run the pipeline](../../docs/world.md)

All rows are advisory. Rates below are percentages. AUPRO uses 8-connected ground-truth regions and integrates to 30% background false positives at the 128 × 128 evaluation grid. This is the repository's implementation, not a claim of exact parity with another benchmark package. See linked JSON for per-family counts and one-sided 95% bounds.

## DINOv2 and SigLIP 2

| Product | Method | Defects | Good flagged | Precision | Recall | F1 | Escape | False call | AUROC | AUPRO | mIoU | Peak hits |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [pcb1](joint/pcb1/evaluation.json) | [coarse](joint/pcb1/lock.json) | 17/50 | 4/50 | 81.0 | 34.0 | 47.9 | 66.0 | 8.0 | 0.743 | 0.612 | 0.121 | 9/50 |
| [pcb1](joint/pcb1/evaluation.json) | [one](joint/pcb1/lock.json) | 14/50 | 5/50 | 73.7 | 28.0 | 40.6 | 72.0 | 10.0 | 0.771 | 0.799 | 0.108 | 9/50 |
| [pcb1](joint/pcb1/evaluation.json) | [bank](joint/pcb1/lock.json) | 18/50 | 4/50 | 81.8 | 36.0 | 50.0 | 64.0 | 8.0 | 0.838 | 0.836 | 0.197 | 16/50 |
| [pcb1](joint/pcb1/evaluation.json) | [fusion](joint/pcb1/lock.json) | 14/50 | 4/50 | 77.8 | 28.0 | 41.2 | 72.0 | 8.0 | 0.803 | 0.797 | 0.145 | 11/50 |
| [pcb1](joint/pcb1/evaluation.json) | [text](joint/pcb1/lock.json) | 12/50 | 1/50 | 92.3 | 24.0 | 38.1 | 76.0 | 2.0 | 0.759 | 0.196 | 0.003 | 0/50 |
| [pcb2](joint/pcb2/evaluation.json) | [coarse](joint/pcb2/lock.json) | 6/50 | 2/50 | 75.0 | 12.0 | 20.7 | 88.0 | 4.0 | 0.641 | 0.521 | 0.039 | 4/50 |
| [pcb2](joint/pcb2/evaluation.json) | [one](joint/pcb2/lock.json) | 7/50 | 3/50 | 70.0 | 14.0 | 23.3 | 86.0 | 6.0 | 0.715 | 0.644 | 0.041 | 4/50 |
| [pcb2](joint/pcb2/evaluation.json) | [bank](joint/pcb2/lock.json) | 16/50 | 6/50 | 72.7 | 32.0 | 44.4 | 68.0 | 12.0 | 0.744 | 0.720 | 0.132 | 12/50 |
| [pcb2](joint/pcb2/evaluation.json) | [fusion](joint/pcb2/lock.json) | 10/50 | 4/50 | 71.4 | 20.0 | 31.2 | 80.0 | 8.0 | 0.704 | 0.662 | 0.093 | 8/50 |
| [pcb2](joint/pcb2/evaluation.json) | [text](joint/pcb2/lock.json) | 5/50 | 5/50 | 50.0 | 10.0 | 16.7 | 90.0 | 10.0 | 0.669 | 0.193 | 0.000 | 0/50 |
| [pcb3](joint/pcb3/evaluation.json) | [coarse](joint/pcb3/lock.json) | 12/50 | 1/51 | 92.3 | 24.0 | 38.1 | 76.0 | 2.0 | 0.798 | 0.563 | 0.076 | 6/50 |
| [pcb3](joint/pcb3/evaluation.json) | [one](joint/pcb3/lock.json) | 4/50 | 1/51 | 80.0 | 8.0 | 14.5 | 92.0 | 2.0 | 0.834 | 0.620 | 0.046 | 4/50 |
| [pcb3](joint/pcb3/evaluation.json) | [bank](joint/pcb3/lock.json) | 16/50 | 0/51 | 100.0 | 32.0 | 48.5 | 68.0 | 0.0 | 0.887 | 0.723 | 0.138 | 12/50 |
| [pcb3](joint/pcb3/evaluation.json) | [fusion](joint/pcb3/lock.json) | 14/50 | 2/51 | 87.5 | 28.0 | 42.4 | 72.0 | 3.9 | 0.864 | 0.706 | 0.103 | 10/50 |
| [pcb3](joint/pcb3/evaluation.json) | [text](joint/pcb3/lock.json) | 8/50 | 0/51 | 100.0 | 16.0 | 27.6 | 84.0 | 0.0 | 0.728 | 0.049 | 0.000 | 0/50 |
| [pcb4](joint/pcb4/evaluation.json) | [coarse](joint/pcb4/lock.json) | 11/50 | 4/51 | 73.3 | 22.0 | 33.8 | 78.0 | 7.8 | 0.798 | 0.594 | 0.033 | 4/50 |
| [pcb4](joint/pcb4/evaluation.json) | [one](joint/pcb4/lock.json) | 11/50 | 2/51 | 84.6 | 22.0 | 34.9 | 78.0 | 3.9 | 0.904 | 0.767 | 0.036 | 8/50 |
| [pcb4](joint/pcb4/evaluation.json) | [bank](joint/pcb4/lock.json) | 7/50 | 2/51 | 77.8 | 14.0 | 23.7 | 86.0 | 3.9 | 0.915 | 0.827 | 0.022 | 2/50 |
| [pcb4](joint/pcb4/evaluation.json) | [fusion](joint/pcb4/lock.json) | 7/50 | 1/51 | 87.5 | 14.0 | 24.1 | 86.0 | 2.0 | 0.889 | 0.809 | 0.026 | 3/50 |
| [pcb4](joint/pcb4/evaluation.json) | [text](joint/pcb4/lock.json) | 18/50 | 0/51 | 100.0 | 36.0 | 52.9 | 64.0 | 0.0 | 0.908 | 0.309 | 0.012 | 0/50 |
| [capsules](joint/capsules/evaluation.json) | [coarse](joint/capsules/lock.json) | 16/50 | 0/30 | 100.0 | 32.0 | 48.5 | 68.0 | 0.0 | 0.837 | 0.703 | 0.087 | 10/50 |
| [capsules](joint/capsules/evaluation.json) | [one](joint/capsules/lock.json) | 21/50 | 1/30 | 95.5 | 42.0 | 58.3 | 58.0 | 3.3 | 0.934 | 0.923 | 0.125 | 16/50 |
| [capsules](joint/capsules/evaluation.json) | [bank](joint/capsules/lock.json) | 30/50 | 2/30 | 93.8 | 60.0 | 73.2 | 40.0 | 6.7 | 0.935 | 0.945 | 0.153 | 19/50 |
| [capsules](joint/capsules/evaluation.json) | [fusion](joint/capsules/lock.json) | 17/50 | 1/30 | 94.4 | 34.0 | 50.0 | 66.0 | 3.3 | 0.905 | 0.927 | 0.120 | 12/50 |
| [capsules](joint/capsules/evaluation.json) | [text](joint/capsules/lock.json) | 12/50 | 1/30 | 92.3 | 24.0 | 38.1 | 76.0 | 3.3 | 0.765 | 0.348 | 0.003 | 0/50 |
| [tiles](joint/tiles/evaluation.json) | [coarse](joint/tiles/lock.json) | 11/34 | 0/47 | 100.0 | 32.4 | 48.9 | 67.6 | 0.0 | 0.800 | 0.662 | 0.092 | 7/33 |
| [tiles](joint/tiles/evaluation.json) | [one](joint/tiles/lock.json) | 14/34 | 4/47 | 77.8 | 41.2 | 53.8 | 58.8 | 8.5 | 0.793 | 0.670 | 0.095 | 12/33 |
| [tiles](joint/tiles/evaluation.json) | [bank](joint/tiles/lock.json) | 14/34 | 1/47 | 93.3 | 41.2 | 57.1 | 58.8 | 2.1 | 0.788 | 0.685 | 0.102 | 9/33 |
| [tiles](joint/tiles/evaluation.json) | [fusion](joint/tiles/lock.json) | 11/34 | 0/47 | 100.0 | 32.4 | 48.9 | 67.6 | 0.0 | 0.795 | 0.690 | 0.103 | 9/33 |
| [tiles](joint/tiles/evaluation.json) | [text](joint/tiles/lock.json) | 13/34 | 4/47 | 76.5 | 38.2 | 51.0 | 61.8 | 8.5 | 0.697 | 0.368 | 0.011 | 1/33 |
| [candle](joint/candle/evaluation.json) | [coarse](joint/candle/lock.json) | 7/50 | 0/50 | 100.0 | 14.0 | 24.6 | 86.0 | 0.0 | 0.830 | 0.886 | 0.041 | 3/50 |
| [candle](joint/candle/evaluation.json) | [one](joint/candle/lock.json) | 20/50 | 3/50 | 87.0 | 40.0 | 54.8 | 60.0 | 6.0 | 0.823 | 0.874 | 0.146 | 14/50 |
| [candle](joint/candle/evaluation.json) | [bank](joint/candle/lock.json) | 22/50 | 2/50 | 91.7 | 44.0 | 59.5 | 56.0 | 4.0 | 0.912 | 0.917 | 0.160 | 17/50 |
| [candle](joint/candle/evaluation.json) | [fusion](joint/candle/lock.json) | 12/50 | 0/50 | 100.0 | 24.0 | 38.7 | 76.0 | 0.0 | 0.901 | 0.928 | 0.101 | 9/50 |
| [candle](joint/candle/evaluation.json) | [text](joint/candle/lock.json) | 31/50 | 1/50 | 96.9 | 62.0 | 75.6 | 38.0 | 2.0 | 0.924 | 0.626 | 0.006 | 0/50 |
| [cashew](joint/cashew/evaluation.json) | [coarse](joint/cashew/lock.json) | 32/50 | 1/25 | 97.0 | 64.0 | 77.1 | 36.0 | 4.0 | 0.895 | 0.867 | 0.125 | 14/50 |
| [cashew](joint/cashew/evaluation.json) | [one](joint/cashew/lock.json) | 38/50 | 2/25 | 95.0 | 76.0 | 84.4 | 24.0 | 8.0 | 0.921 | 0.951 | 0.202 | 27/50 |
| [cashew](joint/cashew/evaluation.json) | [bank](joint/cashew/lock.json) | 30/50 | 2/25 | 93.8 | 60.0 | 73.2 | 40.0 | 8.0 | 0.906 | 0.949 | 0.187 | 25/50 |
| [cashew](joint/cashew/evaluation.json) | [fusion](joint/cashew/lock.json) | 40/50 | 3/25 | 93.0 | 80.0 | 86.0 | 20.0 | 12.0 | 0.933 | 0.950 | 0.176 | 28/50 |
| [cashew](joint/cashew/evaluation.json) | [text](joint/cashew/lock.json) | 22/50 | 0/25 | 100.0 | 44.0 | 61.1 | 56.0 | 0.0 | 0.740 | 0.325 | 0.008 | 1/50 |

## Visual ablation

| Product | Method | Defects | Good flagged | Precision | Recall | F1 | Escape | False call | AUROC | AUPRO | mIoU | Peak hits |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| [pcb1](visual/pcb1/evaluation.json) | [coarse](visual/pcb1/lock.json) | 17/50 | 4/50 | 81.0 | 34.0 | 47.9 | 66.0 | 8.0 | 0.743 | 0.612 | 0.121 | 9/50 |
| [pcb1](visual/pcb1/evaluation.json) | [one](visual/pcb1/lock.json) | 14/50 | 5/50 | 73.7 | 28.0 | 40.6 | 72.0 | 10.0 | 0.771 | 0.799 | 0.108 | 9/50 |
| [pcb1](visual/pcb1/evaluation.json) | [bank](visual/pcb1/lock.json) | 18/50 | 4/50 | 81.8 | 36.0 | 50.0 | 64.0 | 8.0 | 0.838 | 0.836 | 0.197 | 16/50 |
| [pcb1](visual/pcb1/evaluation.json) | [fusion](visual/pcb1/lock.json) | 14/50 | 4/50 | 77.8 | 28.0 | 41.2 | 72.0 | 8.0 | 0.803 | 0.797 | 0.145 | 11/50 |
| [pcb1](visual/pcb1/evaluation.json) | [relative](visual/pcb1/lock.json) | 10/50 | 3/50 | 76.9 | 20.0 | 31.7 | 80.0 | 6.0 | 0.743 | 0.817 | 0.090 | 9/50 |
| [pcb1](visual/pcb1/evaluation.json) | [adaptive](visual/pcb1/lock.json) | 12/50 | 4/50 | 75.0 | 24.0 | 36.4 | 76.0 | 8.0 | 0.740 | 0.811 | 0.087 | 9/50 |
| [pcb2](visual/pcb2/evaluation.json) | [coarse](visual/pcb2/lock.json) | 6/50 | 2/50 | 75.0 | 12.0 | 20.7 | 88.0 | 4.0 | 0.641 | 0.521 | 0.039 | 4/50 |
| [pcb2](visual/pcb2/evaluation.json) | [one](visual/pcb2/lock.json) | 7/50 | 3/50 | 70.0 | 14.0 | 23.3 | 86.0 | 6.0 | 0.715 | 0.644 | 0.041 | 4/50 |
| [pcb2](visual/pcb2/evaluation.json) | [bank](visual/pcb2/lock.json) | 16/50 | 6/50 | 72.7 | 32.0 | 44.4 | 68.0 | 12.0 | 0.744 | 0.720 | 0.132 | 12/50 |
| [pcb2](visual/pcb2/evaluation.json) | [fusion](visual/pcb2/lock.json) | 10/50 | 4/50 | 71.4 | 20.0 | 31.2 | 80.0 | 8.0 | 0.704 | 0.662 | 0.093 | 8/50 |
| [pcb2](visual/pcb2/evaluation.json) | [relative](visual/pcb2/lock.json) | 14/50 | 7/50 | 66.7 | 28.0 | 39.4 | 72.0 | 14.0 | 0.715 | 0.714 | 0.128 | 11/50 |
| [pcb2](visual/pcb2/evaluation.json) | [adaptive](visual/pcb2/lock.json) | 9/50 | 4/50 | 69.2 | 18.0 | 28.6 | 82.0 | 8.0 | 0.678 | 0.691 | 0.069 | 6/50 |
| [pcb3](visual/pcb3/evaluation.json) | [coarse](visual/pcb3/lock.json) | 12/50 | 1/51 | 92.3 | 24.0 | 38.1 | 76.0 | 2.0 | 0.798 | 0.563 | 0.076 | 6/50 |
| [pcb3](visual/pcb3/evaluation.json) | [one](visual/pcb3/lock.json) | 4/50 | 1/51 | 80.0 | 8.0 | 14.5 | 92.0 | 2.0 | 0.834 | 0.620 | 0.046 | 4/50 |
| [pcb3](visual/pcb3/evaluation.json) | [bank](visual/pcb3/lock.json) | 16/50 | 0/51 | 100.0 | 32.0 | 48.5 | 68.0 | 0.0 | 0.887 | 0.723 | 0.138 | 12/50 |
| [pcb3](visual/pcb3/evaluation.json) | [fusion](visual/pcb3/lock.json) | 14/50 | 2/51 | 87.5 | 28.0 | 42.4 | 72.0 | 3.9 | 0.864 | 0.706 | 0.103 | 10/50 |
| [pcb3](visual/pcb3/evaluation.json) | [relative](visual/pcb3/lock.json) | 15/50 | 0/51 | 100.0 | 30.0 | 46.2 | 70.0 | 0.0 | 0.851 | 0.727 | 0.129 | 11/50 |
| [pcb3](visual/pcb3/evaluation.json) | [adaptive](visual/pcb3/lock.json) | 16/50 | 0/51 | 100.0 | 32.0 | 48.5 | 68.0 | 0.0 | 0.827 | 0.733 | 0.124 | 11/50 |
| [pcb4](visual/pcb4/evaluation.json) | [coarse](visual/pcb4/lock.json) | 11/50 | 4/51 | 73.3 | 22.0 | 33.8 | 78.0 | 7.8 | 0.798 | 0.594 | 0.033 | 4/50 |
| [pcb4](visual/pcb4/evaluation.json) | [one](visual/pcb4/lock.json) | 11/50 | 2/51 | 84.6 | 22.0 | 34.9 | 78.0 | 3.9 | 0.904 | 0.767 | 0.036 | 8/50 |
| [pcb4](visual/pcb4/evaluation.json) | [bank](visual/pcb4/lock.json) | 7/50 | 2/51 | 77.8 | 14.0 | 23.7 | 86.0 | 3.9 | 0.915 | 0.827 | 0.022 | 2/50 |
| [pcb4](visual/pcb4/evaluation.json) | [fusion](visual/pcb4/lock.json) | 7/50 | 1/51 | 87.5 | 14.0 | 24.1 | 86.0 | 2.0 | 0.889 | 0.809 | 0.026 | 3/50 |
| [pcb4](visual/pcb4/evaluation.json) | [relative](visual/pcb4/lock.json) | 2/50 | 1/51 | 66.7 | 4.0 | 7.5 | 96.0 | 2.0 | 0.830 | 0.788 | 0.005 | 0/50 |
| [pcb4](visual/pcb4/evaluation.json) | [adaptive](visual/pcb4/lock.json) | 2/50 | 1/51 | 66.7 | 4.0 | 7.5 | 96.0 | 2.0 | 0.800 | 0.761 | 0.005 | 0/50 |
| [capsules](visual/capsules/evaluation.json) | [coarse](visual/capsules/lock.json) | 16/50 | 0/30 | 100.0 | 32.0 | 48.5 | 68.0 | 0.0 | 0.837 | 0.703 | 0.087 | 10/50 |
| [capsules](visual/capsules/evaluation.json) | [one](visual/capsules/lock.json) | 21/50 | 1/30 | 95.5 | 42.0 | 58.3 | 58.0 | 3.3 | 0.934 | 0.923 | 0.125 | 16/50 |
| [capsules](visual/capsules/evaluation.json) | [bank](visual/capsules/lock.json) | 30/50 | 2/30 | 93.8 | 60.0 | 73.2 | 40.0 | 6.7 | 0.935 | 0.945 | 0.153 | 19/50 |
| [capsules](visual/capsules/evaluation.json) | [fusion](visual/capsules/lock.json) | 17/50 | 1/30 | 94.4 | 34.0 | 50.0 | 66.0 | 3.3 | 0.905 | 0.927 | 0.120 | 12/50 |
| [capsules](visual/capsules/evaluation.json) | [relative](visual/capsules/lock.json) | 31/50 | 2/30 | 93.9 | 62.0 | 74.7 | 38.0 | 6.7 | 0.921 | 0.944 | 0.162 | 20/50 |
| [capsules](visual/capsules/evaluation.json) | [adaptive](visual/capsules/lock.json) | 20/50 | 1/30 | 95.2 | 40.0 | 56.3 | 60.0 | 3.3 | 0.902 | 0.945 | 0.113 | 13/50 |
| [tiles](visual/tiles/evaluation.json) | [coarse](visual/tiles/lock.json) | 11/34 | 0/47 | 100.0 | 32.4 | 48.9 | 67.6 | 0.0 | 0.800 | 0.662 | 0.092 | 7/33 |
| [tiles](visual/tiles/evaluation.json) | [one](visual/tiles/lock.json) | 14/34 | 4/47 | 77.8 | 41.2 | 53.8 | 58.8 | 8.5 | 0.793 | 0.670 | 0.095 | 12/33 |
| [tiles](visual/tiles/evaluation.json) | [bank](visual/tiles/lock.json) | 14/34 | 1/47 | 93.3 | 41.2 | 57.1 | 58.8 | 2.1 | 0.788 | 0.685 | 0.102 | 9/33 |
| [tiles](visual/tiles/evaluation.json) | [fusion](visual/tiles/lock.json) | 11/34 | 0/47 | 100.0 | 32.4 | 48.9 | 67.6 | 0.0 | 0.795 | 0.690 | 0.103 | 9/33 |
| [tiles](visual/tiles/evaluation.json) | [relative](visual/tiles/lock.json) | 6/34 | 0/47 | 100.0 | 17.6 | 30.0 | 82.4 | 0.0 | 0.719 | 0.766 | 0.041 | 4/33 |
| [tiles](visual/tiles/evaluation.json) | [adaptive](visual/tiles/lock.json) | 2/34 | 0/47 | 100.0 | 5.9 | 11.1 | 94.1 | 0.0 | 0.737 | 0.777 | 0.007 | 2/33 |
| [candle](visual/candle/evaluation.json) | [coarse](visual/candle/lock.json) | 7/50 | 0/50 | 100.0 | 14.0 | 24.6 | 86.0 | 0.0 | 0.830 | 0.886 | 0.041 | 3/50 |
| [candle](visual/candle/evaluation.json) | [one](visual/candle/lock.json) | 20/50 | 3/50 | 87.0 | 40.0 | 54.8 | 60.0 | 6.0 | 0.823 | 0.874 | 0.146 | 14/50 |
| [candle](visual/candle/evaluation.json) | [bank](visual/candle/lock.json) | 22/50 | 2/50 | 91.7 | 44.0 | 59.5 | 56.0 | 4.0 | 0.912 | 0.917 | 0.160 | 17/50 |
| [candle](visual/candle/evaluation.json) | [fusion](visual/candle/lock.json) | 12/50 | 0/50 | 100.0 | 24.0 | 38.7 | 76.0 | 0.0 | 0.901 | 0.928 | 0.101 | 9/50 |
| [candle](visual/candle/evaluation.json) | [relative](visual/candle/lock.json) | 13/50 | 1/50 | 92.9 | 26.0 | 40.6 | 74.0 | 2.0 | 0.855 | 0.908 | 0.101 | 11/50 |
| [candle](visual/candle/evaluation.json) | [adaptive](visual/candle/lock.json) | 16/50 | 3/50 | 84.2 | 32.0 | 46.4 | 68.0 | 6.0 | 0.757 | 0.896 | 0.109 | 11/50 |
| [cashew](visual/cashew/evaluation.json) | [coarse](visual/cashew/lock.json) | 32/50 | 1/25 | 97.0 | 64.0 | 77.1 | 36.0 | 4.0 | 0.895 | 0.867 | 0.125 | 14/50 |
| [cashew](visual/cashew/evaluation.json) | [one](visual/cashew/lock.json) | 38/50 | 2/25 | 95.0 | 76.0 | 84.4 | 24.0 | 8.0 | 0.921 | 0.951 | 0.202 | 27/50 |
| [cashew](visual/cashew/evaluation.json) | [bank](visual/cashew/lock.json) | 30/50 | 2/25 | 93.8 | 60.0 | 73.2 | 40.0 | 8.0 | 0.906 | 0.949 | 0.187 | 25/50 |
| [cashew](visual/cashew/evaluation.json) | [fusion](visual/cashew/lock.json) | 40/50 | 3/25 | 93.0 | 80.0 | 86.0 | 20.0 | 12.0 | 0.933 | 0.950 | 0.176 | 28/50 |
| [cashew](visual/cashew/evaluation.json) | [relative](visual/cashew/lock.json) | 17/50 | 0/25 | 100.0 | 34.0 | 50.7 | 66.0 | 0.0 | 0.801 | 0.936 | 0.128 | 17/50 |
| [cashew](visual/cashew/evaluation.json) | [adaptive](visual/cashew/lock.json) | 27/50 | 1/25 | 96.4 | 54.0 | 69.2 | 46.0 | 4.0 | 0.894 | 0.952 | 0.131 | 14/50 |
| [chewinggum](visual/chewinggum/evaluation.json) | [coarse](visual/chewinggum/lock.json) | 48/50 | 3/25 | 94.1 | 96.0 | 95.0 | 4.0 | 12.0 | 0.978 | 0.808 | 0.224 | 38/50 |
| [chewinggum](visual/chewinggum/evaluation.json) | [one](visual/chewinggum/lock.json) | 47/50 | 0/25 | 100.0 | 94.0 | 96.9 | 6.0 | 0.0 | 0.996 | 0.890 | 0.388 | 41/50 |
| [chewinggum](visual/chewinggum/evaluation.json) | [bank](visual/chewinggum/lock.json) | 46/50 | 0/25 | 100.0 | 92.0 | 95.8 | 8.0 | 0.0 | 0.969 | 0.871 | 0.369 | 41/50 |
| [chewinggum](visual/chewinggum/evaluation.json) | [fusion](visual/chewinggum/lock.json) | 47/50 | 4/25 | 92.2 | 94.0 | 93.1 | 6.0 | 16.0 | 0.969 | 0.857 | 0.197 | 44/50 |
| [chewinggum](visual/chewinggum/evaluation.json) | [relative](visual/chewinggum/lock.json) | 45/50 | 0/25 | 100.0 | 90.0 | 94.7 | 10.0 | 0.0 | 0.969 | 0.880 | 0.399 | 40/50 |
| [chewinggum](visual/chewinggum/evaluation.json) | [adaptive](visual/chewinggum/lock.json) | 45/50 | 0/25 | 100.0 | 90.0 | 94.7 | 10.0 | 0.0 | 0.988 | 0.879 | 0.391 | 40/50 |
| [fryum](visual/fryum/evaluation.json) | [coarse](visual/fryum/lock.json) | 14/50 | 0/25 | 100.0 | 28.0 | 43.8 | 72.0 | 0.0 | 0.848 | 0.553 | 0.036 | 8/50 |
| [fryum](visual/fryum/evaluation.json) | [one](visual/fryum/lock.json) | 18/50 | 0/25 | 100.0 | 36.0 | 52.9 | 64.0 | 0.0 | 0.903 | 0.757 | 0.068 | 12/50 |
| [fryum](visual/fryum/evaluation.json) | [bank](visual/fryum/lock.json) | 20/50 | 0/25 | 100.0 | 40.0 | 57.1 | 60.0 | 0.0 | 0.909 | 0.777 | 0.084 | 15/50 |
| [fryum](visual/fryum/evaluation.json) | [fusion](visual/fryum/lock.json) | 18/50 | 0/25 | 100.0 | 36.0 | 52.9 | 64.0 | 0.0 | 0.883 | 0.708 | 0.073 | 15/50 |
| [fryum](visual/fryum/evaluation.json) | [relative](visual/fryum/lock.json) | 21/50 | 0/25 | 100.0 | 42.0 | 59.2 | 58.0 | 0.0 | 0.858 | 0.780 | 0.087 | 14/50 |
| [fryum](visual/fryum/evaluation.json) | [adaptive](visual/fryum/lock.json) | 18/50 | 0/25 | 100.0 | 36.0 | 52.9 | 64.0 | 0.0 | 0.866 | 0.746 | 0.075 | 12/50 |

## Shared runtime and robustness

Each path computes all of its maps per image. Perturbations count changes in the four-reference bank decision on the first ten normal calibration images. The last column counts both directions of change.

| Path | Set | p95 ms | Images/s | Brighter | Blur | Rotation | Scale | Total / 40 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| joint | [pcb1](joint/pcb1/stress.json) | 113.9 | 8.9 | 0 | 0 | 0 | 1 | 1 |
| joint | [pcb2](joint/pcb2/stress.json) | 114.2 | 8.9 | 0 | 0 | 0 | 0 | 0 |
| joint | [pcb3](joint/pcb3/stress.json) | 113.0 | 9.1 | 1 | 0 | 0 | 0 | 1 |
| joint | [pcb4](joint/pcb4/stress.json) | 115.4 | 8.8 | 0 | 1 | 1 | 0 | 2 |
| joint | [capsules](joint/capsules/stress.json) | 116.7 | 8.7 | 0 | 1 | 3 | 0 | 4 |
| joint | [tiles](joint/tiles/stress.json) | 73.6 | 14.2 | 0 | 0 | 3 | 0 | 3 |
| joint | [candle](joint/candle/stress.json) | 122.2 | 8.7 | 0 | 1 | 0 | 0 | 1 |
| joint | [cashew](joint/cashew/stress.json) | 116.0 | 8.8 | 1 | 1 | 1 | 0 | 3 |
| visual | [pcb1](visual/pcb1/stress.json) | 67.0 | 18.5 | 0 | 0 | 0 | 1 | 1 |
| visual | [pcb2](visual/pcb2/stress.json) | 52.2 | 19.4 | 0 | 0 | 0 | 0 | 0 |
| visual | [pcb3](visual/pcb3/stress.json) | 50.9 | 20.3 | 1 | 0 | 0 | 0 | 1 |
| visual | [pcb4](visual/pcb4/stress.json) | 53.6 | 19.4 | 0 | 1 | 1 | 0 | 2 |
| visual | [capsules](visual/capsules/stress.json) | 56.3 | 19.1 | 0 | 1 | 3 | 0 | 4 |
| visual | [tiles](visual/tiles/stress.json) | 30.3 | 34.5 | 0 | 0 | 3 | 0 | 3 |
| visual | [candle](visual/candle/stress.json) | 79.8 | 15.4 | 0 | 1 | 0 | 0 | 1 |
| visual | [cashew](visual/cashew/stress.json) | 53.0 | 19.2 | 1 | 1 | 1 | 0 | 3 |
| visual | [chewinggum](visual/chewinggum/stress.json) | 56.1 | 18.9 | 0 | 0 | 1 | 1 | 2 |
| visual | [fryum](visual/fryum/stress.json) | 51.7 | 19.6 | 0 | 0 | 0 | 0 | 0 |

## Selective SAM 3 refinement

IoU includes missed annotated defects. The added median time is per flagged image. Original calls stay fixed.

| Set | Reviewed | Changed masks | Baseline mIoU | Refined mIoU | Median ms |
|---|---:|---:|---:|---:|---:|
| [pcb1](joint/pcb1/refine.json) | 22 | 17 | 0.1969 | 0.1998 | 299.9 |
| [tiles](joint/tiles/refine.json) | 15 | 11 | 0.1024 | 0.1037 | 272.3 |
