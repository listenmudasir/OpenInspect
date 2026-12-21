# OpenInspect Architecture

## Good-only station

`openinspect studio` serves [teach.html](openinspect/teach.html) from a loopback process. [workbench.py](openinspect/workbench.py) accepts operator-selected files or explicit camera grabs, isolates calibration from teaching, saves models by content digest and writes per-batch evidence. [teach.py](openinspect/teach.py) resolves pose, computes registered statistical maps and calibrates image maxima on independent good parts. All model decisions are advisory.

[The pilot auditor](openinspect/pilot.py) joins locked batch records to a planned capture roster and independent QA file, counts first views and identifies repeatability failures. [The study script](tools/teach_benchmark.py) tests the same inference code on archived PCB captures. See the [operating guide](docs/teach.md) and [evaluation limits](benchmarks/teach-v1/README.md). This path is separate from the browser-only reference tool, the ONNX workflow and the approved shadow runner.

## Dense inspection path

The [localization workflow](docs/localize.md) shares dataset validation, the supervised split, the classical comparator, threshold calibration and exact confidence bounds with recipe search. It keeps its own model format and decision vocabulary.

```text
images + group IDs ──► split validation by group ──► support + fit normals
                                                          │
support masks ──────────────────────────────► masked head │
normal patches ─────────────────────────────► memory bank ├─► model.npz
image labels ───────────────────────────────► classifier  │
                                                          ▼
calibration ──► cutoff per method ──► locked.json ──► score test once per method
                                                          │
test masks ──► point hits and overlap ◄───────────────────┘
```

- [localize.py](openinspect/localize.py) builds the three predictors. Without support masks it omits the masked head. The primary is fixed by this choice. Test masks enter after the lock.
- [compare.py](openinspect/compare.py) reconstructs each calibration cutoff and decision from saved scores. It verifies rosters, metrics and gate outcomes, then counts paired disagreements and optional workload projections.
- [local_review.py](openinspect/local_review.py) checks the evidence and model hashes, opens one CPU session, and replays the primary or scores an unlabeled directory. The batch includes its study ID and per-file hashes. Checksums detect mismatches within a trusted archive. Sign and control access to approved artifacts separately.

The dense path cannot export a standalone runner, write to the shadow station or authorize line disposition. A study directory includes private image names and fitted model parameters. Restrict access to reports and overlays.

## Packages

- `openinspect.data`: dataset discovery, split and integrity checks.
- `openinspect.search`: fitting, method comparison, threshold selection and export.
- `openinspect.runtime`: inspection methods, registration and portable runner implementation.
- `openinspect.report` / `openinspect.studio`: study reports and local workbench.
- `openinspect.ledger` / `openinspect.monitor`: approved shadow station and evidence review.
- `openinspect.trends` / `openinspect.discovery`: descriptive grouping and trend summaries.
- `openinspect.board_design` / `openinspect.pcba` / `openinspect.pcba_report` read assembly designs, score sites and render paired review crops independently of the recipe workflow.
- `tools.audit_benchmarks` recomputes validation and test metrics from saved recipe study records. It generates the public evidence view or a private HTML snapshot.

## Execution boundaries

The engineering workflow is separate from the exported runner. A qualified recipe is serialized as `recipe.json` plus `parameters.npz`, then can run without the full engineering repository.

The shadow station loads one approved runner archive, validates its recipe and checksum, and persists replayable evidence in SQLite.

## PCB product boundary

PCBA AOI and solder-paste SPI are separate inspection workflows. Share panel
identity, recipes, evidence, approval and monitoring services, but keep
acquisition configurations, measurement outputs, defect taxonomies and
qualification records specific to each workflow. PCBA AOI is based on
post-reflow visible imagery; SPI requires calibrated 3D paste measurements
before component placement. The existing grayscale recipe format does not yet
represent either complete workflow.

## Reliability boundaries

The hardware-neutral camera layer provides UVC/OpenCV, image-directory,
simulated, Basler/Pylon and generic GenICam/Harvesters adapters. These vendor
adapters have not been qualified on physical cameras. Live acquisition is
synchronous and writes local evidence plus JSONL status only; it has no bounded
processing queue, hardware trigger, PLC, digital I/O or safety controller.
Hikrobot and additional SDKs can be added through the adapter interface. The
repository cannot provide physical line synchronization or certified
actuation.

## Next architectural milestone

Add vendor-specific validation and a bounded persistent runtime without changing
the existing recipe format. The runner and station remain independent of GUI
and engineering dependencies.
