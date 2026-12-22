# Open-world baseline v1

This is an advisory research comparison of frozen visual and text encoders on
public industrial images. It evaluates reference-guided spatial similarity,
frozen text contrast, and a visual-only ablation. It is not a reimplementation
of AnomalyDINO, WinCLIP, AnomalyCLIP, AnomalyGPT or InspectorGPT.

See the [engineering review](../../docs/open-world-plan.md) for the repository
audit, related work, dataset-access notes and prioritized architecture.
[`scores.md`](scores.md) contains operating points, ranking/localization
metrics, latency and the separate SAM 3 refinement experiment.

## Study design

- DINOv2 Small and SigLIP 2 Base checkpoints are pinned by revision in
  `openinspect/foundation.py`; weights are not redistributed.
- Each product study uses four good references, normal-only calibration, a
  locked threshold, and an untouched labeled test subset. The text method uses
  fixed normal/defect descriptions and has no target-trained prompts.
- The joint series contains PCB1–PCB4, capsules, magnetic tiles, candle and
  cashew. The visual-only series adds chewinggum and fryum. Product-specific
  study files record image hashes, groups, calibration and locked test
  predictions.
- Rates use per-image test decisions. The one-sided 95% exact binomial bounds
  assume independent observations; the archives do not establish that each
  image represents an independent physical part.
- Pixel metrics use a 128 × 128 score grid. This repository's AUPRO uses
  8-connected ground-truth regions and is integrated through 30% background
  false-positive rate; it is not asserted to match another benchmark package
  exactly. Missing or empty annotations are not treated as proof of
  localization performance.
- Reported latency is the study process's per-image read/decode/map time on the
  recorded environment. It excludes camera acquisition, PLC exchange and line
  synchronization.

All studies are `SHADOW_ONLY`. Results are selected and reported per product;
they do not establish transfer to a new product, new defect family, new lot or
production line. No threshold is portable without independent calibration and
qualification.

## Verify the archived results

The consistency verifier checks study locks, sample rosters, thresholds,
recorded predictions, metric summaries, latency summaries and the generated
score table. It needs the base NumPy/OpenCV environment but does not load model
weights. It does not rerun inference or independently authenticate the
archived per-image maps:

```sh
python -m tools.world_benchmarks
```

To rerun inference, obtain each dataset from its authoritative source, prepare
the directory layout described in [the workflow guide](../../docs/world.md),
install `.[foundation]`, and explicitly allow model downloads if required.
Follow all dataset access terms in the [research review](../../docs/open-world-plan.md).
The repository does not redistribute benchmark images.

## Interpretation

High AUROC or AUPRO does not imply a useful threshold. For example, the
four-reference DINOv2 bank's PCB4 AUROC is high while its locked recall is
low. On PCB1–PCB4 the same method detects 18/50, 16/50, 16/50 and 7/50
defective images, respectively. These results are not acceptable as an
industrial inspector. See the complete table and confidence bounds before
interpreting any individual method.

SAM 3 was evaluated only as an optional mask-refinement step on already
flagged PCB1 and magnetic-tile images. Its small aggregate overlap changes do
not validate defect detection, segmentation for other products or an automatic
decision role.
