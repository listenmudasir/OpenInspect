# Reproduce the inspection studies

The [open-dataset evaluation record](../benchmarks/open-data-2026-12-20/README.md)
preserves the pre-overhaul baselines and links to the
[post-overhaul comparative rerun](../benchmarks/open-data-2026-12-20/overhaul/README.md).
The rerun improved PCB recall but all public-dataset studies remain on hold.
Older studies below are historical and are not a substitute for those records.

[Explore test scores](https://listenmudasir.github.io/OpenInspect/explore.html) · [Archived and repeated timings](../BENCHMARKS.md)

The recorded studies used a minimum recall of 90%, a maximum false-call rate of 5% and a p95 read, decode and score limit of 25 ms. The settings demonstrate the software. Actual production limits must come from the target use case.

**Historical environment** · Linux x86-64, Intel Core i9-10900E, Python 3.10, NumPy 2.2.6, OpenCV headless 4.12.0.88, one OpenCV thread. Scores may vary with numerical libraries. Latency varies with hardware and file caching. A fixed method order resolves ties within each eligibility class.

## DeepPCB · paired inspection

[Dataset and terms](https://github.com/tangsanli5201/DeepPCB) · [Split preparation](../tools/prepare.py) · [Run summary](../benchmarks/pcb/results.json) · [Test scores](../benchmarks/pcb/test.csv)

DeepPCB contains aligned template and test pairs. The authors added artificial defects to the imagery and specify research use only. This experiment uses a custom group split and an image-level classification task. Scores do not correspond to the original object detection leaderboard.

```sh
git clone https://github.com/tangsanli5201/DeepPCB.git ../DeepPCB
git -C ../DeepPCB checkout 08e98c4db5922613fb97176eb3d6497d48260cb1
python tools/prepare.py pcb ../DeepPCB/PCBData data/deeppcb
python -m openinspect data/deeppcb --out runs/board
```

**Current outcome — input error, exit 1.** The exposure guard stops the study at `fit/good/77000005_0_0.png`. Only 94 of its 102,400 pixels fall below intensity 247. The corresponding template and the template for `00041043_0_0.png` also fail the guard. Sparse binary patterns can resemble saturation. No current runner is exported. Do not remove failed inputs to recover a passing score.

The results linked above predate this guard. To reproduce the historical evaluation in a separate checkout after preparing the dataset, run the following from the repository root.

```sh
study="$PWD/data/deeppcb"
git worktree add --detach ../openinspect-historical 7bbe60b
(
  cd ../openinspect-historical
  python -m openinspect "$study" --out runs/board
  python tools/replay.py "$study" runs/board
  python tools/peak_check.py ../DeepPCB/PCBData runs/board
)
```

Each 640 × 640 pair yields four non-overlapping 320 × 320 quadrants. Exclude quadrants that clip any annotation. A crop with one or more complete boxes counts as defective. A crop without an intersecting annotation counts as good. Unannotated defects remain possible. Skip flat inputs and repeated grayscale captures. The split is deterministic from the upstream text files and SHA-256 sorting.

| Stage | Upstream groups | Good | Defect |
| --- | --- | ---: | ---: |
| Fit | 13000, 77000 | 65 | 0 |
| Validation | 44000, 50600, 12100, 12300, 90100 | 141 | 420 |
| Test | 00041 | 88 | 299 |

The script takes up to 48 parent pairs per development group. Groups 12100, 12300 and 90100 use the upstream test list. The other groups use the trainval list. The final evaluation uses 200 parent pairs from group 00041. All retained quadrants of each pair stay together.

**Development history.** The [first study](../benchmarks/first/pcb.json) flagged 251 of 269 annotated crops and 7 of 77 unmarked crops. It failed the false-call requirement. We inspected errors around crop edges and compared neighborhood settings on those development groups. The revised edge method uses three pixels of tolerance and a 5 × 5 average with zero padding. We added the previous evaluation groups to validation, then evaluated the revised approach on reserved group 00041. The studies use different test sets, so their difference does not isolate the effect of that change.

**Historical reserved evaluation.** The fixed edge threshold was 108.96 after midpoint calibration (previously 108.48). This rerun uses the same reserved crops as the original report. The method flagged 283 of 299 annotated crops, missed 16 and flagged 2 of 88 unmarked crops. In all 283 correctly flagged crops, the strongest response was inside at least one labeled box using inclusive coordinates. This checks one point per image. It does not establish box-level recall, mask accuracy or performance across independent factories. The exported runner reproduced all 387 peak locations and decisions.

## Magnetic tiles · a held export

[Source images](https://github.com/abin24/Magnetic-tile-defect-datasets.) · [Recorded run](../benchmarks/tiles/results.json) · [Test scores](../benchmarks/tiles/test.csv)

```sh
git clone https://github.com/abin24/Magnetic-tile-defect-datasets..git ../tiles
git -C ../tiles checkout cc4eb530b57b9cb7225bf76023873043ffd50655
python tools/prepare.py tiles ../tiles data/tiles
python -m openinspect data/tiles --out runs/tiles
```

The final command should return 2. Open `runs/tiles/index.html`. The [current study](../benchmarks/open-data-2026-12-20/overhaul/tiles/results.json) selected Variation map, which detected 5/34 defective images and flagged 5/47 good images.

**Historical baseline at `f4c706a`.** Binary core detected **2 of 34** defective images and flagged 3 of 47 good images. It missed 32 defects. The [previous run](https://github.com/listenmudasir/OpenInspect/blob/96b0181/benchmarks/tiles/test.csv) detected 3 of 34. The score of 35.18 for `exp3_num_105826.png` falls between the old cutoff of 34.96 and the new midpoint of 35.38. This change cost one detection while preserving validation decisions. Both runs failed qualification. No runner exists to replay. The peak check requires DeepPCB box annotations.

**Protocol limitation.** We retained the original exp3 preprocessing for comparability. Direct resizing to 320 × 240 distorts aspect ratios. The fit median combines unregistered images, so corresponding pixels can represent different structures. This violates the assumptions of the reference-based methods. Binary core also used the default intensity split of 127 on grayscale surfaces. The hold describes this configuration and cannot establish general performance on magnetic tiles. An aligned evaluation with aspect-preserving crops would require a separate study.

Within each category, order files by SHA-256. Use 70 good images for fitting, 40 for validation and the remaining 47 for test. Use the first half of each defect category for validation and the remainder for test. These are image-level splits. Physical part identity was unavailable. This group was also explored during earlier development. Surface texture, scale and alignment vary substantially. The poor results argue against deployment on this dataset.

## Connector fixture · software regression

The original [96-image test](../benchmarks/connectors-held/results.json) is a required HOLD regression. With 0 false calls on 48 good images, the one-sided 95% upper bound is 6.05%. This exceeds the 5% limit. The default generator preserves these inputs. The command exits 2 and no archive is written.

```sh
python tools/connectors.py data/small
python -m openinspect data/small --out runs/held
```

For the [starter archive](runner.zip), a separate [synthetic test cohort](results.json) uses seed 20261220, 120 good and 120 defective images. The original 24 fit and 72 validation captures, selection rules, threshold and qualification limits are unchanged. The normal and defective captures are generated from the same procedural fixture as the development data. This tests packaging and qualification logic only.

```sh
python tools/connectors.py data/connectors --packaging
python -m openinspect data/connectors --out runs/a
python -m openinspect data/connectors --out runs/b
python tools/check_repeat.py runs/a runs/b
python tools/replay.py data/connectors runs/a
python tools/check_demo.py
```

Edge tolerance flagged 120/120 defects and 0/120 good images. The lower recall bound was 97.53% and the upper false-call bound was 2.47%. The standalone program reproduced all 240 decisions and peak locations. The [interactive report](https://listenmudasir.github.io/OpenInspect/connector.html) and published CSVs describe this cohort. The five original sample images remain as a separate installation check.

[Return to the project](../README.md)
