# Reference-guided open-world studies

The experimental `openinspect-world` workflow ranks suspicious captures for
review on products with few or no labeled defects. It is not a production
disposition system. Every output is advisory; a high or low score is not a
qualified PASS or FAIL.

## Install

The base package remains CPU-first and does not install foundation-model
dependencies. From the repository root, install the optional extra:

```sh
python -m pip install ".[foundation]"
```

The DINOv2 Small and SigLIP 2 Base checkpoints are pinned in
`openinspect/foundation.py`. Model code does not download weights implicitly.
Use `--download` when you explicitly allow Hugging Face access; otherwise the
weights must already be cached locally. Use only checkpoints whose license and
intended use are acceptable for your application. See
[`NOTICE.md`](../NOTICE.md) and the [research and licensing review](open-world-plan.md).

## Uncalibrated review

For visual comparison, provide one to eight verified good views of the same
product and a directory of new captures:

```sh
openinspect-world rank incoming/ \
  --reference references/good-01.png \
  --reference references/good-02.png \
  --out runs/un-calibrated
```

The ranking is deliberately uncalibrated: overlays are relative, and bright
areas can also occur on good parts. Review every capture and do not infer a
failure rate from its queue order.

For text-only exploration, omit references and provide both descriptions:

```sh
openinspect-world rank incoming/ \
  --normal "an intact molded connector" \
  --defect "a connector with a cracked housing" \
  --out runs/text-review
```

Text contrast is a hypothesis, not a defect decision. It does not provide
pixel-accurate segmentation or explain why a capture is defective.

The local browser workbench offers the same review-only modes:

```sh
openinspect-world studio --device cpu
```

It binds to loopback. Keep the printed URL private. The workbench keeps image
bytes in process memory; exported JSON contains filenames, scores, model
metadata and review records, not source images.

## Locked research study

For a reproducible study, use separate reference, normal-calibration and test
groups. The folder adapter reads this layout:

```text
data/product/
  fit/good/
  validation/good/
  test/good/
  test/defect/
```

Use `groups.csv` with `image,group` columns when multiple captures belong to
one physical part. Keep all views of a part in one partition. `--shots` chooses
up to eight sorted images from `fit/good`; validation defects are never used
to fit the normal-reference detector or select its threshold.

For example:

```sh
openinspect-world study data/product \
  --product product-revision-a \
  --shots 4 \
  --mode vision \
  --out runs/product-study
```

The study locks the model revision, reference hashes, roster, calibration
scores and thresholds before scoring test captures. Add `--masks data/labels`
to include aligned single-channel PNG masks, or `--manifest roster.jsonl` to
provide an explicit roster. Manifest rows identify `product`, `role`, `image`,
`group` and `truth`; defect rows may also identify `mask`, `family` or `boxes`.
Input and annotation hashes are checked. The mask directory must mirror the
relative paths in the manifest.

`--mode both` adds frozen text contrast as a separate method; it does not fuse
text into the visual threshold. `--mode text` does not use normal references.
These settings are exploratory research choices, not a validated recipe
selection rule.

To apply a locked visual study to an unlabeled folder:

```sh
openinspect-world inspect runs/product-study incoming/ data/product \
  --method bank \
  --out runs/product-review
```

The result is `REVIEW`, `NO_SIGNAL` or `ERROR`, never an automatic pass. Errors
must remain visible and be investigated. Study and review directories can
contain private file names, overlays, maps and model metadata; restrict access
and retention accordingly.

## Archived baseline and limitations

The archived DINOv2/SigLIP experiments and the standalone evidence verifier
are described in [`benchmarks/world-v1`](../benchmarks/world-v1/README.md).
The verifier runs without PyTorch or model weights:

```sh
python -m tools.world_benchmarks
```

The baseline does not integrate Qwen-VL, DINOv3 or SAM 3 into the inspection
decision path. `tools/refine_sam.py` is a separate, optional research
postprocessor; it cannot change the original detector call. Supervised mask
training remains in the separate [`localize` workflow](localize.md), and the
good-only spatial workflow remains in [Teach](teach.md). These are not yet one
unified model or qualification API.
`openinspect.backend.InspectionBackend` is a Python typing contract for
injected implementations, not a plugin registry; the CLI currently constructs
only the bundled `Frozen` backend.

Public image-level benchmarks are not independent physical-part qualification.
The archived operating points remain `SHADOW_ONLY`, and none demonstrates
production readiness or cross-domain guarantees. Use a fresh, group-separated
and QA-reviewed cohort before making claims about a product or manufacturing
line.
