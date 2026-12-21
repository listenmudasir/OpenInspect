# Learned patch inspection on CPU

For the separate MobileNetV3 comparison with mask supervision, see [CPU localization](localize.md). This page describes the ResNet-18 recipe.

**Can a model fitted to normal texture find defects that pixel comparison misses?** On the previously studied magnetic tile split, the learned method flagged 17 defective images. Binary core flagged two. The learned model missed half the defects, doubled the false calls and exceeded the latency limit. **Export remained blocked.**

[Validation leaderboard](../benchmarks/tiles-learned/results.json) · [Frozen recipe settings](../benchmarks/tiles-learned/locked.json) · [All test scores](../benchmarks/tiles-learned/test.csv) · [Audit script](../tools/tile_audit.py)

## Run on your own parts

Use Python 3.10–3.12 for the pinned export environment. From the repository root, install the optional runtime and export the encoder once. The first export downloads the public TorchVision ResNet-18 weights unless already cached. Use only trusted model files.

```sh
python -m pip install ".[learned]" "onnxruntime==1.23.2" "onnx==1.16.0"
python -m pip install "torch==2.5.1" "torchvision==0.20.1" --index-url https://download.pytorch.org/whl/cpu
python tools/export_encoder.py runs/encoder.onnx
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m openinspect data/parts --encoder runs/encoder.onnx --out runs/comparison
```

Use the [same folder structure](data.md) as a classical study. The CLI compares up to eight candidates on validation, locks one and evaluates it on test. Use `--learned-only` to evaluate the deep method independently. Without `--encoder` the six normal-only methods and, where eligible, the supervised texture classifier run without ONNX.

Open `runs/comparison/index.html` even on exit 2. A HOLD includes the reference, input, response map and CSV evidence. If the learned recipe qualifies, its [standalone runner](deployment.md) embeds the ONNX graph and normal memory in the checksummed parameter archive. Install the runner's requirements. PyTorch is only needed for graph export. The exported model contains part-derived information and pretrained weights. Review both before sharing.

## How the score works

The method adapts the patch memory idea from [Roth et al., Towards Total Recall in Industrial Anomaly Detection](https://arxiv.org/abs/2106.08265). This implementation uses a smaller backbone, a bounded reservoir and a simplified maximum-distance score. It does not reproduce the published PatchCore benchmark.

1. Register when enabled, crop the inspection region, resize to 160 × 160 and normalize grayscale against the three ImageNet channels. The frozen [ResNet-18](https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.resnet18.html) encoder pools layer 2 and layer 3 features over 3 × 3 neighborhoods, upsamples the coarse grid, normalizes each scale and concatenates them into 400 descriptors of 384 values each.
2. Use only fit/good descriptors. Keep at most 16,384 via seeded random priorities, project to 32 dimensions and greedily select up to 512 diverse exemplars by farthest-first traversal. Store the original descriptors. The seed is 512.
3. For each query patch, find its closest exemplar in the original feature space. Bilinearly resize the 20 × 20 Euclidean distance map to the inspection region. The largest response sets the image score and peak. The median reference in the viewer provides visual context. It does not enter the learned score.
4. Apply the [same qualification rules](methods.md) to every candidate. The learned method comes last in the fixed tie order. A high anomaly score indicates a feature mismatch. The peak does not establish defect location or dimensions.

## Magnetic tile evidence

The [original protocol](benchmarks.md#magnetic-tiles--a-held-export) produces 70 good fit images, 72 validation images and 81 test images. The encoder saw no tile labels in pretraining or memory construction. Validation labels determined selection and cutoff. The same test files were examined in prior development, so this is a retrospective comparison. The original aspect distortion, uncertain part identity and variable pose remain limitations.

| Locked method | Validation defects flagged | Test defects flagged | Good test images flagged | Read + score p95 |
| --- | ---: | ---: | ---: | ---: |
| [Binary core, historical](../benchmarks/tiles/results.json) | 6/32 | 2/34 | 3/47 | 1.59 ms |
| [Deep patch memory, seven candidates](../benchmarks/tiles-learned/results.json) | 13/32 | 17/34 | 6/47 | 29.11 ms |

The validation cutoff was 0.89184. No candidate met the 90% recall, 5% false-call and 25 ms limits. Among defective images, 16 were flagged only by the learned method, one only by binary core, one by both and 16 by neither. The learned-only run yielded identical test decisions. Timing includes file reads, decoding, inference and memory search on the recorded host. It excludes camera acquisition and controller communication.

### Where did the detector respond?

| Family | Defective images | Classical flagged | Learned flagged | Learned peaks inside mask among flagged |
| --- | ---: | ---: | ---: | ---: |
| Blowhole | 10 | 0 | 5 | 1/5 |
| Break | 8 | 0 | 5 | 1/5 |
| Crack | 5 | 0 | 2 | 0/2 |
| Fray | 2 | 0 | 1 | 1/1 |
| Uneven | 9 | 2 | 4 | 0/4 |
| **Total** | **34** | **2** | **17** | **3/17** |

The [post-run audit](../benchmarks/tiles-learned/families.json) joins the test filenames to upstream categories and masks. It resizes masks by nearest neighbor, treats values over 127 as foreground and checks one peak per flagged image. Fourteen flagged defective images had peaks outside the mask. The score can respond to background, boundaries or normal texture. A point check cannot identify the cause. These samples are too small to qualify a defect family.

### Reproduce and inspect failures

Prepare the [upstream tiles](benchmarks.md#magnetic-tiles--a-held-export) and encoder above, then run the following commands individually. The study exits 2 on HOLD.

```sh
python -m openinspect data/tiles --encoder runs/encoder.onnx --out runs/tiles-joint
python tools/tile_audit.py ../tiles runs/tiles-joint --overlays runs/overlay-check
python tools/tile_audit.py ../tiles benchmarks/tiles
```

The local overlays draw the annotated boundary in green and the predicted peak in orange. Inspect missed defects as well as flagged parts. The repository contains measured results only. It does not distribute source tile images or encoder weights.

### Numerical and export checks

The recorded run used Python 3.10, NumPy 2.2.6, OpenCV 4.12.0.88 and ONNX Runtime 1.23.2 on CPU, with one thread each for OpenCV, BLAS and ONNX inference. The export used Torch 2.5.1, TorchVision 0.20.1 and ONNX 1.16.0. The maximum absolute feature difference across three deterministic PyTorch/ONNX inputs was 4.85 × 10⁻⁷ or less. [The lock](../benchmarks/tiles-learned/locked.json) records the graph digest. Exporter versions may change graph bytes.

The learned-only synthetic connector run flagged 48/48 defects and 0/48 good images, with 27.11 ms test p95. It failed the 25 ms gate. A **separate packaging check** with a 100 ms budget permitted export. The isolated runner reproduced all 96 decisions and peak locations. This check tests portability only.

```sh
python tools/connectors.py data/connectors
python -m openinspect data/connectors --encoder runs/encoder.onnx --learned-only --max-ms 100 --out runs/packaging
python tools/replay.py data/connectors runs/packaging
```
