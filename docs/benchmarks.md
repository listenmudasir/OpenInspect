# Reproduce the inspection studies

All three studies used a minimum recall of 90%, a maximum false-call rate of 5% and a p95 scoring limit of 25 ms. The settings demonstrate the software. Actual production limits must come from the target use case.

**Recorded environment** · Linux x86-64, Intel Core i9-10900E, Python 3.10, NumPy 2.2.6, OpenCV headless 4.12.0.88, one OpenCV thread. Scores may vary with numerical libraries. Latency and ordering of tied candidates vary with the computer.

## DeepPCB · paired inspection

[Dataset and terms](https://github.com/tangsanli5201/DeepPCB) · [Split preparation](../tools/prepare.py) · [Run summary](../benchmarks/pcb/results.json) · [Test scores](../benchmarks/pcb/test.csv)

DeepPCB contains aligned template and test pairs. The authors added artificial defects to the imagery and specify research use only. This experiment uses a custom group split and an image-level classification task. Scores do not correspond to the original object detection leaderboard.

```sh
git clone https://github.com/tangsanli5201/DeepPCB.git ../DeepPCB
git -C ../DeepPCB checkout 08e98c4db5922613fb97176eb3d6497d48260cb1
python tools/prepare.py pcb ../DeepPCB/PCBData data/deeppcb
python -m openinspect data/deeppcb --out runs/board
python tools/replay.py data/deeppcb runs/board
python tools/peak_check.py ../DeepPCB/PCBData runs/board
```

Each 640 × 640 pair yields four non-overlapping 320 × 320 quadrants. Exclude quadrants that clip any annotation. A crop with one or more complete boxes counts as defective. A crop without an intersecting annotation counts as good. Unannotated defects remain possible. Skip flat inputs and repeated grayscale captures. The split is deterministic from the upstream text files and SHA-256 sorting.

| Stage | Upstream groups | Good | Defect |
| --- | --- | ---: | ---: |
| Fit | 13000, 77000 | 65 | 0 |
| Validation | 44000, 50600, 12100, 12300, 90100 | 141 | 420 |
| Test | 00041 | 88 | 299 |

The script takes up to 48 parent pairs per development group. Groups 12100, 12300 and 90100 use the upstream test list. The other groups use the trainval list. The final evaluation uses 200 parent pairs from group 00041. All retained quadrants of each pair stay together.

**Development history.** The [first study](../benchmarks/first/pcb.json) flagged 251 of 269 annotated crops and 7 of 77 unmarked crops. It failed the false-call requirement. We inspected errors around crop edges and compared neighborhood settings on those development groups. The revised edge method uses three pixels of tolerance and a 5 × 5 average with zero padding. We added the previous evaluation groups to validation, then evaluated the revised approach on reserved group 00041. The studies use different test sets, so their difference does not isolate the effect of that change.

**Reserved evaluation.** The fixed edge threshold was 108.48. The method flagged 283 of 299 annotated crops, missed 16 and flagged 2 of 88 unmarked crops. In all 283 correctly flagged crops, the strongest response was inside at least one labeled box using inclusive coordinates. This checks one point per image. It does not establish box-level recall, mask accuracy or performance across independent factories. The exported runner reproduced all 387 peak locations and decisions.

## Magnetic tiles · a held export

[Source images](https://github.com/abin24/Magnetic-tile-defect-datasets.) · [Recorded run](../benchmarks/tiles/results.json) · [Test scores](../benchmarks/tiles/test.csv)

```sh
git clone https://github.com/abin24/Magnetic-tile-defect-datasets..git ../tiles
git -C ../tiles checkout cc4eb530b57b9cb7225bf76023873043ffd50655
python tools/prepare.py tiles ../tiles data/tiles
python -m openinspect data/tiles --out runs/tiles
```

The final command should return 2. Open `runs/tiles/index.html`. The best validation candidate missed 31 of 34 defective images in the diagnostic test. It also flagged 3 of 47 good images. No recipe was exported.

We used the exp3 filename prefix and resized variable crops to 320 × 240. Within each category, order files by SHA-256. Use 70 good images for fitting, 40 for validation and the remaining 47 for test. Use the first half of each defect category for validation and the remainder for test. These are image-level splits. Physical part identity was unavailable. This group was also explored during earlier development. Surface texture, scale and alignment vary substantially. The poor results argue against deployment on this dataset.

## Connector fixture · software regression

[Generator](../tools/connectors.py) · [Results](results.json) · [Interactive report](https://listenmudasir.github.io/OpenInspect/)

The synthetic fixture has eight contacts with simulated missing contacts, bridges and dark pits. It includes small pose, intensity, focus and noise changes. The seeded run uses 24 good fit images, 72 validation images and 96 test images. The exported program reproduced all 96 decisions and peak locations. Use this to test installation, interactive inspection and export. It supplies no evidence of real connector yield.

[Return to the project](../README.md)
