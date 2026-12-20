# OpenInspect Product Vision

OpenInspect is a local, CPU-first inspection platform for PCB manufacturing. The target portfolio includes two separate workflows: post-reflow PCBA optical inspection and pre-placement solder-paste inspection (SPI). They share station, recipe, evidence and review infrastructure, but require distinct sensing, models, measurements and qualification.

## Current scope

- Offline fit, validation and test workflow.
- Independent image runner.
- Fiducial registration.
- Local SQLite shadow monitoring and operator review.
- Visual grouping and descriptive trend reports.
- Optional ONNX patch-memory inspection.

## Target scope

The intended commercial workflow is **Connect, Capture, Teach, Optimize, Validate, Deploy, Monitor**. The first target is a fixed product family and controlled station, not universal PCB support.

- **PCBA AOI:** post-reflow, visible component-presence, placement/orientation and visible solder-defect checks. Hidden joints such as BGA connections are outside a 2D camera claim.
- **Solder-paste SPI:** pre-placement paste area, position and 3D height/volume measurement. This requires a suitable calibrated 3D sensor; it is not just another grayscale anomaly recipe.
- **Shared platform:** panel/board/side identity, fiducial registration, recipe and revision control, traceable results, review and shadow operation.

## Product principles

- Do not silently convert ERROR or timeout into CLEAR.
- Keep test data independent and lock the recipe before test scoring.
- Never promote a failed or unapproved recipe automatically.
- Prefer measured industrial evidence over benchmark claims.
- Keep customer images, recipes and production records local unless explicitly authorized.

## Status

- **Implemented:** offline recipe selection, independent export and local shadow monitoring.
- **Tested:** software unit and replay tests.
- **Benchmark-validated:** limited public and synthetic datasets; see [BENCHMARKS.md](BENCHMARKS.md).
- **PCBA AOI / SPI qualified:** neither workflow is implemented or qualified on production hardware or representative plant data.
- **Production-validated:** not demonstrated.
