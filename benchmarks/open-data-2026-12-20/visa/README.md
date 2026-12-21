# VisA PCB evaluation record — 2026-12-20

This is the pre-overhaul one-class baseline. See the
[post-overhaul comparative rerun](../overhaul/README.md) for updated results.

## Dataset and license

VisA was released by Yang Zou, Jongheon Jeong, Latha Pemula, Dongqing Zhang
and Onkar Dabeer with their ECCV 2022 work, [SPot-the-Difference Self-Supervised
Pre-training for Anomaly Detection and Segmentation](https://github.com/amazon-science/spot-diff).
The official `LICENSE-DATASET` identifies the dataset as CC BY 4.0. Attribution
is required. The downloaded archive is retained in the local cache only; the separate [Studio samples](../../../docs/studio/samples/manifest.json) contain attributed training and validation examples.

- Archive SHA-256: `2eb8690c803ab37de0324772964100169ec8ba1fa3f7e94291c9ca673f40f362`
- Official split CSV: `split_csv/1cls.csv`
- Split CSV SHA-256: `a48557e6033318cb90556f706196bc9d247a776a23ea51aecee5a80dd0332995`
- Per-category prepared manifests: [`pcb1/`](pcb1/), [`pcb2/`](pcb2/),
  [`pcb3/`](pcb3/), [`pcb4/`](pcb4/)

## Protocol

Each PCB category is evaluated as a separate one-class recipe:

1. Use every official `train/normal` image as fit data.
2. Sort official test rows independently within `normal` and `anomaly` by
   SHA-256 of their source relative path.
3. Assign the first half of each label to validation and the remaining half to
   the locked test split.
4. Fit candidate methods on training normals; select method and threshold on
   validation only; score the locked test partition once.

This is a custom partition of the dataset's official test rows, not a result
reported on the official benchmark protocol. The official split identifies
images rather than physical PCB instances. Repeated physical units across
partitions cannot be ruled out. Images retain their source dimensions and are
converted to grayscale by the OpenInspect reader. The task is binary
image-level OK/defect classification; masks are preserved as provenance but
not used for localization metrics.

Command for each category:

```sh
python tools/prepare_visa.py /path/to/VisA \
  /path/to/spot-diff/split_csv/1cls.csv pcb1 /path/to/prepared/pcb1
python -m openinspect /path/to/prepared/pcb1 \
  --out benchmarks/open-data-2026-12-20/visa/pcb1 \
  --min-recall 0.90 --max-false 0.05 --max-ms 25
```

Repeat with `pcb2`, `pcb3` and `pcb4`. Source paths, labels, image hashes,
official partitions and derived partitions are recorded in each category's
`source_manifest.csv` and `manifest.json`.

## Results

All categories failed qualification. The recall gate was 90%, false-call gate
5%, and read/decode/score p95 limit 25 ms.

| Category | Selected method | Test defects detected | Test good flagged | Recall | False-call rate | Read + score p95 | Status |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| PCB1 | Smoothed difference | 19/50 | 9/50 | 38.0% | 18.0% | 18.97 ms | HOLD |
| PCB2 | Edge tolerance | 10/50 | 3/50 | 20.0% | 6.0% | 18.73 ms | HOLD |
| PCB3 | Binary core | 9/50 | 2/51 | 18.0% | 3.9% | 18.52 ms | HOLD |
| PCB4 | Binary core | 18/50 | 5/51 | 36.0% | 9.8% | 18.52 ms | HOLD |

Across the four separately fitted recipes, pooled detection was 56/200
defective images (28.0%); 19/202 good images were flagged (9.4%). This pooled
summary is descriptive only: the four category-specific recipes are not one
universal model.

Latency generally met the 25 ms software gate, but detection quality failed
badly. Optimizing runtime alone is not a useful deployment outcome. No runner
was exported for any category. Per-image scores, validation trials, locked
thresholds and source-image hashes are kept in each category directory. The
generated HTML previews are not retained because they embed copies of source
images; this record does not redistribute the dataset.

## Execution environment and limitations

- OpenInspect `0.2.0`; detector and search code based on commit `ee9c808`.
- Python 3.10.12; Linux x86-64; Intel Core i9-10900E CPU; NumPy 2.2.6;
  OpenCV 5.0.0; one OpenCV thread.
- This was a single CPU run. Times are file-read/decode/score percentiles on
  this host, not camera-to-PLC cycle time or throughput certification.
- No defect-family recall, mask localization, confidence intervals, physical
  part grouping, acquisition variation, or factory pilot was measured.
- The results are important negative evidence for the current recipe selection
  workflow on these VisA PCB configurations. They are not a universal proof
  that every future OpenInspect method will fail on all PCBs, nor evidence of
  industrial generalization.
