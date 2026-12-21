# OpenInspect Architecture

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
