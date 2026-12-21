# Does marking defect locations improve inspection?

[All 18 operating points](scorecard.md) · [Fit and inspect your own images](../../docs/localize.md) · [Implementation](../../openinspect/localize.py) · [Audit](../../tools/dense_benchmarks.py)

We compared three methods on the same 563 test images. Every method used a 5% calibration false-call budget and its own frozen cutoff. **All six primary studies are on HOLD.** The results provide evidence for deciding what to try on a new process. They do not establish suitability for automatic acceptance.

## What changed with masks?

- **PCB1.** The masked model flagged 40 of 50 defective boards and two of 50 good boards. The texture classifier flagged 46 and eight. The masked model caught three defects the classifier missed and lost nine the classifier caught. The response peaked inside the annotation on 20 masked reviews versus two classifier reviews. The classifier's peak is a coarse attribution.
- **PCB2 and PCB3.** The classifier found more defective boards with fewer false calls on both products. On PCB3 alone it caught 28/50 with one false call, versus 11/50 with four for mask supervision. A stronger model on another product offers little assurance here.
- **PCB4.** Both methods caught 44/50. Each caught six that the other missed. An ensemble suggested by these outcomes needs independent calibration and a fresh test cohort.
- **Magnetic tiles.** Sixteen positive training masks raised detections from 17/34 with normal memory to 27/34 with mask supervision. False calls rose from 4/47 to 9/47. The masked model detected only four of nine uneven surfaces. It flagged all eight breaks but localized just two by peak. See [family counts](tiles/results.json).
- **Capsules.** The masked model caught 23/50 versus 11/50 with normal memory and 6/50 with the classifier. All three observed zero false calls on 30 good images. The one-sided 95% upper bound is still 9.5%.

## Two true positives, different evidence

| PCB1 · 027.JPG | PCB1 · 010.JPG |
| --- | --- |
| [![Review peak inside the annotated region](pcb1-hit.png)](pcb1-hit.png) | [![Review peak outside the annotation](pcb1-wrong-location.png)](pcb1-wrong-location.png) |
| Peak (614, 709). Score 1.198. IoU 0.107. | Peak (614, 361). Score 0.930. IoU 0.000. |

Both exceeded the 0.842 cutoff. Orange marks the predicted region, yellow the peak and magenta the reference outline. The right-hand response has zero overlap with the labeled defect. Click to inspect at full resolution. These are the first masked PCB1 test reviews in file order with a peak hit and with zero overlap respectively. [Raw records](pcb1/test.csv) · [VisA by Zou et al., adapted under CC BY 4.0](../../NOTICE.md)

## Protocol and limits

Each product has its own model. The [training protocol](../../docs/localize.md#what-the-comparison-controls) uses precomputed groups and separates support, calibration and test. There are 25 positive support masks per VisA product and 16 for tiles. The classical model uses image labels. The memory uses normals for fitting. The masked head uses pixel annotations. All three use defect labels to set cutoffs. This measures a trade-off between kinds of supervision. Only the two dense predictors share an encoder. The memory is an adaptation of PatchCore. These data cannot support a ranking against published PatchCore, EfficientAD or commercial AOI systems.

The [VisA split](../open-data-2026-12-20/visa/README.md) takes fit normals from official training. Each official test class is divided by path hash between validation and the final test. This differs from the official one-class benchmark. The [tile protocol](../../docs/benchmarks.md#magnetic-tiles--a-held-export) retains the earlier unaligned exp3 crops resized to 320 × 240. Source masks are resized by nearest neighbor and every nonzero pixel counts. The empty annotation for `exp3_num_45042.png` stays in the image count and is excluded from the 33 location checks. Different mask conventions and sampling make the [older ResNet study](../../docs/learned.md) a separate experiment.

The test sets were examined during development. The archived run corrects an earlier sampler that coupled normal memory selection to the number of positive masks. We isolated the random stream and reran all six studies. Classical and masked test scores and decisions were unchanged. Memory results here supersede the initial trial. Use unseen lots for independent confirmation. No serial, operator or lot independence is established by these public image IDs.

The operating requirements were recall ≥90%, false calls ≤5% and p95 ≤25 ms. Test rates also require one-sided exact 95% confidence bounds. No public cohort here has the 59 good images needed to substantiate a 5% upper limit even with zero observed false calls. More samples alone cannot fix the observed missed defects. AUROC describes ranking over cutoffs. Point hits and mean intersection over union (IoU) describe location at the locked cutoff. Mean IoU includes missed annotated defects as zero. None of these measures counts individual defect instances.

## Audit or reproduce

```sh
python -m pip install .
python -m tools.dense_benchmarks
openinspect-compare benchmarks/dense-v1/tiles --volume 10000 --defects 100
```

The audit recomputes thresholds, decisions, counts, metrics and gates from archived scores and checks replay totals. Verifying a peak against the original pixels requires the [image and model reproduction procedure](../../docs/localize.md#reproduce-the-public-datasets). Each folder contains the input hashes and group manifest, selected training rows, calibration scores, locked settings, test predictions, summary and primary replay totals. The fitted models and source data stay local.

Recorded on Linux with an Intel Core i9-10900E, Python 3.10.12, NumPy 2.2.6, OpenCV headless 4.12.0.88, Torch 2.5.1, TorchVision 0.20.1, ONNX 1.16.0 and ONNX Runtime 1.23.2. CPU inference used one OpenCV and ONNX Runtime thread. Encoder SHA-256 was `77dc3e09db5bb5396fc35acbb56895f88389aca2bb468f3a3d0f9f6d09bae432`. Re-exporting with different builds can change file bytes or floating-point results. Timings include file read, decoding, exposure checks and scoring after warmup. The host was shared. Capture, region extraction, logging, rendering and line I/O are excluded. Measure trigger-to-disposition time on target hardware.
