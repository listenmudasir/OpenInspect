# OpenInspect Product Requirements

This document records the current implementation and the target PCB-manufacturing product requirements. PCBA AOI and solder-paste SPI are separate qualification programs.

## MVP requirements

| Capability | Status | Evidence |
| --- | --- | --- |
| Fit/validation/test isolation | Implemented, Tested | `openinspect/data.py`, `openinspect/search.py`, test suite |
| ROI selection | Implemented, Tested | CLI and Studio |
| Classical method comparison | Implemented, Tested | six classical methods |
| Optional learned method | Implemented, Limited testing | ONNX encoder and patch memory |
| Fiducial registration | Implemented, Tested | registration tests |
| Independent runner | Implemented, Tested | runner replay and checksum tests |
| Immutable approved shadow recipe | Implemented, Tested | SQLite station ledger |
| Operator review and evidence | Implemented, Tested | monitor and ledger tests |
| Camera abstraction | Partial | UVC, simulated, directory, Basler/Pylon and GenICam adapter entry points; no physical camera qualification |
| PLC/industrial I/O | Not implemented | no controller adapter |
| Continuous acquisition runtime | Partial | file-backed shadow ingest and synchronous camera adapters; no persistent bounded line service |
| Multi-region ROI | Partial | PCBA package windows, one rectangular ROI in the general runner |
| Aggregate test confidence bounds | Implemented, Tested | one-sided 95% exact binomial bounds gate export |
| Defect-family qualification | Partial | PCBA reports family counts and bounds, no acceptance gate |
| Authentication and role management | Not implemented | local named review fields only |

## PCB-manufacturing target requirements

| Workflow | Required capability | Current status |
| --- | --- | --- |
| PCBA AOI, post-reflow | Board/panel identity, fiducial alignment, component-level expected-vs-observed presence and placement/orientation checks, visible solder-defect detection and localization | [Offline assembly checks](docs/pcba.md) tested on renders only. No physical ID verification or solder inspection |
| Solder-paste SPI, pre-placement | Calibrated 3D paste area, position, height and volume measurements; comparison with process limits and reference metrology | Not implemented; no SPI sensor integration |
| Both workflows | Separate recipes, labeled datasets, locked physical-panel holdouts, per-defect-family metrics and independent qualification | Not implemented |

Existing public PCB image benchmarks are exploratory anomaly studies. They do
not qualify either component-level PCBA AOI or 3D solder-paste SPI.

## Mandatory safety behavior

An unanswered, invalid or timed-out inspection must be represented as ERROR. A REVIEW is not CLEAR. Live actuation remains outside the current product scope and requires an independently verified controller.
