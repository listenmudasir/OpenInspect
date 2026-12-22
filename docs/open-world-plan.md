# Open-world inspection engineering review

Baseline [3f4efd3](https://github.com/listenmudasir/OpenInspect/tree/3f4efd3). The first question is whether a frozen model can locate anomalies on a new product with four normal references and no labeled defects. Separate ranking performance from the cost of setting a working threshold.

Use the [open-world workflow guide](world.md) for commands and manifest
requirements. This review is a research plan, not a production-readiness claim.

## Repository audit

| Path | Reuse | Constraint and decision |
| --- | --- | --- |
| [Recipe search](../openinspect/search.py) and [runner](../openinspect/runtime.py) | Input checks, guarded registration, point-based recall/false-call/latency gates, repeatable exports | Grayscale reference methods assume repeatable geometry. Keep the portable format stable. |
| [Teach](teach.md) | Local onboarding, good-only calibration, saved models, review overlays and camera grabs | On 402 VisA boards the multiscale method detected 113/200, flagged 6/202 and failed pose checks on 11. Spatial normality breaks for loose objects. Preserve pose errors in fixture mode. |
| [Dense](localize.md) | Supervised mask fitting, image classifier and memory comparator, peak coordinates, audit and replay | Fixed 320 square, full-frame resizing and limited patch bank. Needs labeled calibration defects. Mask supervision cost 41 detections versus the texture classifier across four PCB sets. |
| [Assembly](pcba.md) | CAD identity, site rules and offsets | Synthetic validation only. Anomaly maps cannot prove placement or solder volume. |
| [Station](monitor.md) | Reviewed records, local storage, reconciliation | No trigger-qualified part identity, hard deadline or production disposition. Preserve the interface boundary. |
| [Data](data.md) and [benchmarks](../BENCHMARKS.md) | Historical image rosters and source checks | Product identity and mask meaning vary. Public test images have prior exposure. Freeze new study choices before measuring and identify fresh cohorts. |

## Research decisions

- [AnomalyDINO](https://arxiv.org/abs/2405.14529) motivates a frozen spatial feature bank and nearest-neighbor comparison. Test one reference against four with the same encoder. The implementation here is an independent baseline.
- [WinCLIP](https://arxiv.org/abs/2303.14814) motivates local image windows and paired prompts. [AnomalyCLIP](https://arxiv.org/abs/2310.18961) learns object-agnostic anomaly prompts. Our text experiment uses frozen prompts, so its scores cannot be reported as either published method.
- [AnomalyGPT](https://arxiv.org/abs/2308.15366) uses synthetic anomaly data, prompt learning and a trained decoder; it is not a frozen VLM adapter. [InspectorGPT](https://arxiv.org/abs/2608.29783) describes comparative reasoning trained with chain-of-thought and group-relative policy optimization, plus a separate segmentation branch; its reported approach also requires training, not simply prompting a general VLM. A later comparative VLM should receive a reference, a measured region and a requirement. Record model revision, crop, rationale, abstention and reviewer agreement. Language output has no disposition authority.
- [DINOv3](https://arxiv.org/abs/2508.10104) is the relevant representation-learning work. [Hyper-FSAD](https://arxiv.org/abs/2605.10628) is a separate training-free, language-free few-shot anomaly method based on sparse support matching; do not cite it as DINOv3. Start with transparent distances and inspect failures before adding a learned fusion network.

### Model admission

The model cards for [DINOv2 Small](https://huggingface.co/facebook/dinov2-small) and [SigLIP 2 Base](https://huggingface.co/google/siglip2-base-patch16-224) indicate Apache-2.0. Pin exact snapshots and never bundle weights. DINOv3 is under Meta's separate [DINOv3 license](https://ai.meta.com/resources/models-and-libraries/dinov3-license/), not Apache-2.0; its terms include a “Built with DINOv3” attribution requirement for related UI/documentation. The [DINOv3](https://huggingface.co/facebook/dinov3-vits16-pretrain-lvd1689m) and [SAM 3](https://huggingface.co/facebook/sam3) checkpoints are access-gated and have separate terms; verify checkpoint access, intended use and commercial rights rather than assuming them. A proposed SAM refinement must improve overlap on independent masks without inventing detections. Assess [Qwen2.5-VL](https://huggingface.co/Qwen/Qwen2.5-VL-3B-Instruct) or another comparative model only against blinded expert labels, after checking the exact checkpoint and dependency licenses, with a separate cost budget. None of those integrations is assumed by the first release. The software license cannot grant rights to a checkpoint or dataset.

### Dataset screening

| Source | Protocol and access decision |
| --- | --- |
| [VisA](https://registry.opendata.aws/visa/) | CC BY 4.0. Reuse split files and source masks. Distinguish new categories from previously inspected images. |
| [Magnetic tile](https://github.com/abin24/Magnetic-tile-defect-datasets.) | Existing exp3 crops, with known distortion and one empty test mask. Separate cross-dataset check. Confirm usage terms before external use. |
| [DeepPCB](https://github.com/tangsanli5201/DeepPCB) | Paired boards and boxes. The repository has an MIT license, but confirm that it covers the dataset images and annotations before reuse; do not infer data rights from the code license alone. Keep the current exposure guard. Box annotations cannot substitute for pixel masks. |
| [HRIPCB](https://robotics.pkusz.edu.cn/resources/datasetENG/) | Synthetic PCB defect localization. Group all derived images by original board, check terms and treat as synthetic. |
| [PCAD](https://ieeexplore.ieee.org/abstract/document/10972598) | 6D pose and assembly data. Preserve pose and physical assembly grouping. Verify release terms first. |
| [MVTec AD](https://www.mvtec.com/research-teaching/datasets/mvtec-ad) and [AD 2](https://www.mvtec.com/research-teaching/datasets/mvtec-ad-2) | CC BY-NC-SA 4.0; the publisher explicitly prohibits commercial use. Follow official test access, including withheld labels. |
| [Real-IAD](https://huggingface.co/datasets/Real-IAD/Real-IAD) | Research access and CC BY-NC-SA. Keep all views of one item together. |
| [KolektorSDD2](https://www.vicos.si/resources/kolektorsdd2/) | CC BY-NC-SA. Useful surface-defect cohort with separate commercial-use approval. |
| [Kaputt](https://huggingface.co/datasets/amazon/kaputt) | CC BY-NC-ND with superseding conditions. Review terms before preparation. No repackaging. |

## Target architecture and sequence

1. **Offline evidence.** A product manifest separates reference, normal calibration and test identities. A frozen encoder yields spatial scores, an optional text contrast supplies a separate hypothesis, and thresholds are locked before test. Measure every baseline with the same roster. Keep supervised fitting in the dense workflow and precision registration in Teach. Never relax their guards.
2. **Generalization.** Freeze the operating plan across products. VisA PCB1–4, capsules and magnetic tiles are development comparisons. Use candle and cashew as previously unevaluated OpenInspect categories. Fixed prompts describe a normal and a damaged product. Compare DINOv2 with one and four references, a two-resolution variant, and a frozen SigLIP prompt baseline. Use first sorted good references, all validation normals, 5% target, no validation defects. Reference-free scores are zero-shot. Target-calibrated decisions require additional normal samples. Never choose a winning threshold on test. Check sensitivity on held-out normal views. Require fresh lots and independently held-out defect families before claiming transfer.
3. **Operator integration.** Bind backend, revision, prompts, optics, references and calibration to a signed recipe. Benchmark encoder conversion against native precision before considering ONNX or TensorRT. Only attach local visual explanations, promptable masks or VLM suggestions with recorded dependency and reviewer provenance.
4. **Physical pilot.** Verify triggers and unique part IDs, bounded queues, restart recovery, independent watchdog and PLC timeouts on an isolated bench. Keep line disposition outside this repository until independent optical, latency, reliability and QA acceptance. Pass and fail require approved per-site thresholds, exact confidence limits, repeatability and monitored drift. An error, timeout or unqualified response cannot release a part.

## Implementation status and priority

The current additive research path has a frozen DINOv2/SigLIP2 implementation,
an `InspectionBackend` protocol, relative-path and image-hash checks, normal
calibration, locked study records, per-image confidence bounds, pixel metrics,
uncalibrated ranking and a local review UI. The protocol is an injection
boundary for tests and future adapters, not yet a backend registry. `Frozen`
still owns both encoder choices, and supervised `localize`, geometric `Teach`
and foundation ranking remain separate workflows.

1. **Stabilize the backend boundary.** Split visual and text encoders into
   independently selectable adapters. Require pinned revision, license,
   preprocessing, map shape, finite-output, failure and reproducibility
   contracts. Add CPU-only fake-backend tests and keep model weights optional.
2. **Make evidence reproducible.** Bind each report to its raw predictions,
   masks, code/config revision and model environment. The existing
   `tools.world_benchmarks` command checks consistency of archived numeric
   reports and regenerates the table; it does not rerun inference or verify
   saved spatial maps because those maps are not archived.
3. **Run controlled generalization studies.** Freeze all choices before test.
   Compare the same images and normal-calibration budget across existing
   methods, one/four references, DINOv2, any admitted DINOv3/SigLIP adapter,
   and text-only scores. Treat public results as development evidence. Use
   new lots, physical-part grouping and defect-family holdouts before making a
   transfer claim.
4. **Add model-assisted review only after evidence.** Evaluate Qwen-VL on
   blinded, expert-labeled regions for localization, abstention, latency and
   hallucination cost. Evaluate SAM only on already detected regions and
   report segmentation overlap without changing the original detection call.
   Neither language nor segmentation output may independently release or
   reject a part.
5. **Qualify a bounded physical station.** Only after visual performance
   passes independent part-level gates, validate camera triggers, identity,
   queue limits, watchdog, restart, latency and review workflow on a bench.
   Keep PLC actuation disabled until a separately approved safety case exists.

### Current workspace blocker

The present worktree intentionally preserves removals from `runtime.py` and
`search.py`. Existing dense, PCBA, pilot, comparison and ledger modules still
import some of the removed helpers, and the checked-in runner archive does not
match the current runner runtime. The full legacy suite therefore cannot pass
without a separate compatibility decision. The open-world work in this change
does not restore those removals; its focused tests and archived-report
consistency check run independently.

### Follow-up experiment

The original geometric mean reduced detections on PCB1 and PCB2. A narrow defect can vanish at coarse resolution. Freeze a second experiment before inspecting chewinggum and fryum. Divide each DINO map by its own median with a 0.02 denominator floor and compare normalized fine evidence with the maximum of both normalized scales. This lets either scale trigger. Broad changes can raise the median and be suppressed. Keep the original bank, one-shot and geometric mean as controls. Repeat the same eight products in vision-only mode, then evaluate the two additional categories. Measure the cost of adding text separately by comparing shared paths on identical products.
