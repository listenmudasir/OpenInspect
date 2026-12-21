# Changelog

## Unreleased

- Added a local teaching application, reusable models, multiscale statistical inspection, camera grabs and an independent QA reconciliation command. The [registered PCB benchmark](benchmarks/teach-v1/README.md) records 402 real-image trials and alignment failures.

- Added CPU patch localization with optional defect masks, paired comparison and workload estimates, offline batch review, and test replay. Published the [six-study evaluation](benchmarks/dense-v1/README.md), including failed operating points.

- Added the browser inspection Studio, with local batch input, rigid registration, pixel masks, ROI measurements and reference-bound settings. Published the 100-image PCB1 evaluation including failures. The synthetic connector report moved to `connector.html`.

- Added an offline evidence explorer with locked scores, error filters and confidence checks across eleven archived studies. CI verifies the explorer against the source CSVs.
- Added top-side assembly inspection with BOM, placement and optional Gerber X3 input, taught markings and per-site review crops. Evaluation is synthetic.

- Synced the package version exposed by `openinspect.__version__` with `pyproject.toml` (`0.2.0`).
- Added an evidence-based product audit and status documents.
- Classified the existing implementation as an offline, CPU-first recipe workflow with local shadow monitoring.
- Recorded hardware, PLC and physical production validation as open blockers.
- Added hardware-neutral camera acquisition adapters for UVC/OpenCV, image
  directories, simulated devices, Basler/Pylon and generic GenICam/Harvesters.
- Added `openinspect-camera discover` and bounded file-backed live shadow capture.
- Added a supervised classical spatial-texture classifier with deterministic,
  group-separated support and calibration splits; retained the existing
  normal-only candidates and fail-closed qualification gates.
- Added one-sided 95% exact Clopper–Pearson recall and false-call bounds to
  independent-test export qualification.
- Rebuilt the published connector runner and recorded post-overhaul public
  dataset results, including the remaining HOLD and DeepPCB guard block.
