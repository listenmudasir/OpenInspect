# OpenInspect Development Roadmap

Status is based on repository inspection and tests, not plant validation.

## Phase 0: Audit

- **Current status:** Implemented.
- **Evidence:** repository audit and software test suite.
- **Remaining:** formal hardware compatibility and external competitive evidence.

## Phase 1: Offline inspection MVP

- **Implemented:** dataset integrity, single ROI, classical comparison, registration, empirical validation, one-sided 95% exact binomial test gates, export and replay.
- **Tested:** unit and subprocess tests.
- **Partial:** UVC, directory, simulated, Basler/Pylon and GenICam/Harvesters acquisition adapters, plus a synchronous shadow runner.
- **Missing:** physical camera qualification, hardware triggering, multiple regions and formal operator permissions.

## Phase 2: Autonomous engineering

- **Partial:** input and registration checks, candidate method comparison and one learned baseline.
- **Missing:** a detector that passes on independent representative parts, defect-family qualification and robust cross-lot evidence.

## Phase 3: Industrial integration

- **Partial:** file-stream shadow station, review ledger, camera adapters and synchronous live shadow capture.
- **Missing:** persistent bounded production runtime, hardware triggering, controller handshakes, independent watchdog and packaging.

## Phase 4: Commercial readiness

- **Missing:** clean-host Windows/Linux deployment evidence, formal support and update mechanisms, hardware compatibility matrix and plant-validated case studies.

## PCB product scope

The target portfolio is **post-reflow PCBA AOI plus pre-placement solder-paste
SPI**. These are separate workflows and must not share a single pass/fail
qualification claim.

- **PCBA AOI:** establish one board family, side, camera/lighting setup and visible defect taxonomy; develop component-level presence, placement/orientation and visible solder checks.
- **SPI:** integrate an appropriate calibrated 3D sensor and validate paste area, position, height and volume against reference metrology.
- **Shared requirements:** preserve panel, board, side, revision and lot identity; register to board fiducials; qualify each defect/measurement family on physically grouped, untouched holdouts.
- **Current status:** neither workflow is implemented or production-qualified. Existing VisA/DeepPCB results are not component-level AOI or SPI evidence.

## Next priority

First, improve detection on representative, QA-labeled and physically grouped
data without tuning on locked test samples. In parallel, validate camera,
trigger and controller behavior on an isolated bench. Then complete a
persistent, bounded runtime with explicit part/frame identity, deadlines,
recovery and independent replay tests. Keep actuation disabled.
