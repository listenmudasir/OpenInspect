# From offline studies to a shadow pilot

This is a development plan. Sections 2–6 track work toward a pilot. Each milestone has a test that must pass before anyone reports it as delivered. A qualified offline recipe alone gives no permission to actuate equipment.

## 1. Adoption prerequisites

The original code has an [MIT license](../LICENSE). [Registration](registration.md) and [input failure handling](deployment.md#failure-handling) are available for offline evaluation. The [registration tests](../tests/test_registration.py) exercise the standalone runner. The synthetic results establish software behavior only. Validate the marks and exposure limits on the target optics before a pilot.

## 2. Detection and measurement

The target PCB-manufacturing portfolio is post-reflow PCBA AOI plus
pre-placement solder-paste SPI. These are separate workflows: PCBA AOI needs
component- and visible-solder-level checks, while SPI needs calibrated 3D
paste measurements. The [top-side assembly workflow](pcba.md) checks placement and markings on generated boards. Physical panel qualification, solder inspection and SPI measurements remain open.

The [ONNX patch memory baseline](learned.md), supervised classical spatial-texture classifier and [pre/post-overhaul public-dataset evaluations](../benchmarks/open-data-2026-12-20/README.md) are implemented. The latest PCB and tile runs still fail qualification; DeepPCB remains blocked by the input guard. EfficientAD, broader family reporting and the remaining acceptance criteria are open.

| Deliverable | Acceptance test |
| --- | --- |
| PatchCore and EfficientAD CPU baselines | Record model source, terms, training images, preprocessing and artifact hashes. Use ONNX Runtime on CPU. Compare each exported score map with the original implementation within a declared tolerance. Use the same part splits, validation-only support/calibration policy, locked test and latency budget as other candidates. Count preprocessing and nearest-neighbor search in latency. |
| Multiple inspection regions | Freeze named regions, thresholds and minimum defect sizes. Test two simultaneous defects with different dispositions. Report every region and prevent a passing region from overriding a failed or invalid one. |
| Calibrated defect geometry | Record scale and calibration uncertainty. Return connected components with positions, width, height and area in pixels and physical units. Verify a scratch length rule on traceable samples below, at and above 0.30 mm. Declare how length is measured and route uncertain boundary cases to review. |
| Defect-family reporting | Report counts, misses, recall and intervals by defect family. Include a regression where strong aggregate performance hides zero detections in one required family. Missing family coverage must block qualification when required. |

The VisA and Magnetic Tile evaluations are recorded, but reuse previously examined test cohorts and cannot support an independent-generalization claim. Next public comparisons should use a fresh, physically grouped holdout after checking dataset terms for the intended use. Keep upstream images and restricted weights out of the repository. Report split manifests and confounding factors, including misregistration.

## 3. QA evidence

- **Confidence limits.** The locked test gate now applies one-sided 95% exact Clopper–Pearson bounds to recall and false calls and records the image denominators. Remaining work is independent, QA-labeled physical-part evidence, part-level confidence bounds, and a reviewed minimum sample plan; public image counts do not establish independent parts.
- **Repeatability.** Capture the same identified parts repeatedly across shifts, operators and fixtures. Report CLEAR/REVIEW flips, error counts and score spread by part. Separate within-part repeatability from between-operator reproducibility. Reserve a full gauge R&R claim for an appropriate measurement study.
- **Robustness.** Sweep brightness, blur, translation and rotation on validation data. Report the first decision change and first ERROR for each perturbation, including units, sample counts and worst affected family. Retain original images and random seeds.
- **Cost-sensitive thresholds.** Accept miss and false-reject costs plus estimated deployment prevalence. Minimize expected validation cost within mandatory quality limits. Verify a small example by exhaustive enumeration. Lock the policy before opening test results.

## 4. Line runtime

The [shadow worker](monitor.md) now reads a persistent stream of file references and stores one result per unique ID. Hardware acquisition, independent deadlines, controller integration and load qualification remain open.

| Deliverable | Acceptance test |
| --- | --- |
| Persistent service | Load an approved recipe once. Compare all decisions against offline replay. Exercise bounded queues, restart, cancellation, overload and malformed requests. Keep the CLI for diagnosis. |
| GenICam camera via Aravis | Demonstrate hardware-triggered acquisition with frame ID, timestamp, exposure and part ID. Inject dropped, duplicated, stale and incomplete frames. Reconcile every trigger. |
| Controller adapter | Select digital I/O, Modbus or OPC UA with the plant. Test in simulation and on an isolated bench. Require a verified handshake for each part. Disconnect the camera, stall processing and interrupt communication. Verify watchdog expiry cannot produce an OK signal or reuse a previous verdict. |
| Timing | Measure from physical trigger to acknowledged OK/NG on the chosen industrial PC, Jetson or ARM target. Record p50, p95, p99, maximum, timeout rate and throughput under representative load. Include startup and recovery separately. |
| Packaging | Test a versioned Docker image and a Windows service on clean hosts. Exercise restart, restricted permissions, configuration persistence, offline install and rollback. |

Any live output requires a separate plant-approved integration and commissioning plan. The shadow pilot must keep actuation disabled.

## 5. Operations and governance

The local station includes a named approval record, SQLite evidence, replay, backups, operator review history, [visual grouping](discovery.md) and descriptive rate alerts. The items below specify the broader deployment targets. Authentication, retention automation, calibrated control limits and formal change control remain open.

- **Traceability.** Store image or durable image reference, timestamp, lot, serial, trigger ID, recipe and runtime versions, scores, decision, timing and error reason. Test record recovery, access controls, retention expiry and disk-full behavior.
- **Version control.** Preserve immutable recipes and evidence. Require named approval with time and reason before promotion. Demonstrate refusal of an unapproved recipe and one-step rollback to a previously approved version.
- **Monitoring.** Plot control charts for confirmed good-part scores and QA-confirmed false calls. Verify alerts under injected drift. Schedule a daily golden-sample check and test missing and failing checks.
- **Operator feedback.** Preserve original decisions alongside attributed confirmations and overrides. Require adjudication before retraining. Enforce split isolation, rerun locked regression tests and require a fresh independent evaluation after test-informed changes. Never promote automatically.

## 6. Shadow pilot

Agree on metrics, target limits, sample size, permitted data and stopping conditions with QA before starting. Run beside the existing process for several weeks without controlling the line. Include different lots, shifts, product variants and restarts.

1. Join the current process and candidate decisions by part ID. Reconcile all missing and duplicate records.
2. Obtain independent QA labels for disagreements and a prespecified sample of agreements. Report the sampling design and account for incomplete verification.
3. Report paired missed defects, false rejects, error and timeout rates, throughput and confidence intervals. Stratify by family, lot and shift. Report unresolved cases separately.
4. Publish only authorized evidence. Obtain explicit permission before using employer or internship data. Keep a private report if publication is prohibited.

A public benchmark cannot substitute for this pilot. Record the responsible QA reviewer and the decision to stop, revise or proceed to a separate commissioning review.
