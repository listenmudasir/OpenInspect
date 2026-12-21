# Production Readiness

**Overall status (2026-12-21): Not production-ready.**

## Detection qualification status

[Offline top-side assembly checks](docs/pcba.md) have synthetic regression
coverage only. No physical assembly study has qualified the workflow. Existing
public PCB anomaly studies cannot establish component-level performance.
Solder-paste SPI remains unimplemented.

The qualification gate requires at least 90% recall, at most 5% false calls,
25 ms p95 read/decode/score, and one-sided 95% exact Clopper–Pearson test
bounds. **No evaluated public dataset qualifies.** The Python VisA PCB study
detects 154/200 defects across four separately fitted models (77.0% pooled
recall); Magnetic Tile detects 5/34 (14.7%); DeepPCB is blocked by the
exposure guard. The [replay audit](BENCHMARKS.md) confirmed 12/202 good images flagged (5.9%). The separate [browser lead detector](benchmarks/studio-pcb1/README.md) flagged only 11/50 defective boards on PCB1. Public image-level results do not
establish independent physical-part performance. See the
[evaluation record](benchmarks/open-data-2026-12-20/README.md).

The new gate makes qualification decisions more defensible; it does not
improve detector accuracy. Detector development and a fresh, QA-labeled,
physically grouped holdout are still required.

## Implemented and tested

- Recipe fitting and independent test gates.
- Exposure and registration failure handling.
- Independent export and replay.
- SQLite shadow ledger and review workflow.
- Evidence integrity and approval checks.
- One-sided 95% exact binomial confidence gates for test recall and false calls.

## Open blockers

- Physical qualification of the software camera adapters.
- Hardware trigger association and reconciliation. [Software attempt reconciliation](docs/reconciliation.md) is available.
- PLC/controller integration.
- Deadline-bounded persistent runtime.
- Access control and formal change control.
- Clean-host deployment and rollback evidence.
- Physical latency, repeatability and recovery testing.
- Representative QA-reviewed plant datasets.
- Physical-part-level statistical evidence; public image counts may not represent independent parts.
- A detector that meets the locked performance and confidence gates on representative production parts.

Production readiness requires an authorized industrial trial, independent performance evidence and explicit QA approval.
