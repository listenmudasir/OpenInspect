# Reconcile camera attempts with an independent roster

The camera CLI assigns an ID to each requested attempt. A run named `J8` starts at `J8-00000001`. Each attempt has its own ID even when no valid frame arrives. Supply a fresh run ID for each run, or omit it for a random prefix. The lot and line remain independent metadata. These IDs identify software attempts only. A physical trigger or carrier ID requires an upstream association.

## Reproduce with five recorded frames

From the repository root after `python -m pip install .`, use a fresh station and capture directory.

```sh
mkdir -p runs/frames
openinspect-monitor init runs/camera.db --runner docs/runner.zip --approved-by "Local demo"
openinspect-camera run --adapter directory --camera examples/images --root runs/frames \
  --db runs/camera.db --run-id J8 --frames 5 --fps 1000 --line A --lot A
openinspect-monitor reconcile runs/camera.db --expected examples/camera-roster.csv
openinspect-monitor verify runs/camera.db
```

The high playback setting reduces artificial sleep. It is not a throughput measurement. The expected outcomes are two CLEAR, three REVIEW and a roster MATCH. The [roster](../examples/camera-roster.csv) is independent of the detector output. Run a second check with a copy of that roster missing its last row. The fifth capture should appear under `unexpected`, and the command should return 2.

## During a trial

Prepare a UTF-8 CSV **before** ingestion from an independent production schedule or trigger log. Include exactly one row per expected capture ID. The header is `part,line,lot`. For JSONL ingestion, use the upstream capture IDs directly. For the camera CLI use the planned run ID and attempt sequence. Reconcile the entire database, including earlier runs. Stop ingestion or select a consistent backup at the agreed cutoff.

| Exit | Meaning | Response |
| --- | --- | --- |
| 0 | MATCH | All expected IDs are present and assigned to the expected line and lot. Review the recorded decisions separately. |
| 2 | INVESTIGATE | Examine missing or unexpected IDs, misrouted captures, ERROR records, damaged evidence and identical image bytes under multiple IDs. |
| 1 | Check could not complete | Correct the input or storage problem and repeat. Empty rosters and duplicate expected IDs are invalid. |

Identical bytes can represent repeated captures of a static scene. Investigate the source before interpreting them as duplicates. Re-encoded copies can escape this check. A match does not prove a unique physical part passed the camera or that a detector was correct. Use `verify` separately to check model integrity and replay the evidence.

## Timing and failure semantics

- The station deadline and the camera deadline both apply. The shorter one wins. Camera processing starts immediately before grab. It includes the file write, decoding, scoring, group assignment and an additional check after inserting evidence into the uncommitted transaction. A timeout discards the tentative verdict and any new group. JSON output uses the committed decision.
- `processing_ms` measures through the pre-insert check for normal outcomes. `elapsed_ms` is sampled after commit, before printing. An elapsed time above the budget can still occur during final commit or delivery. This is a synchronous best-effort check. An independent supervisor must enforce the full trigger-to-result deadline.
- The adapter records host monotonic timestamps, not a synchronized hardware clock. A repeated frame ID or non-increasing host timestamp within a run is an ERROR. A missing or corrupt frame is recorded as an ERROR without substituting the next grab. Camera startup, process termination and database failures can leave no record. That is why the independent roster matters.
- File-based capture supports a single unpaired recipe per station. Paired recipes require JSONL ingestion with explicit reference files. Keep input and output directories separate. No physical output is driven.

## Verification boundary

The [acquisition tests](../tests/test_acquisition.py) cover slow capture and insertion, camera loss, stale frames, same-lot restarts, evidence changes and simulated transport buffer reuse. Tests exercise Mono8 preservation and explicit pixel-format rejection using vendor API doubles. The [Harvester buffer lifecycle](https://harvesters.readthedocs.io/en/latest/TUTORIAL.html) and [Basler grab example](https://github.com/basler/pypylon/blob/master/samples/grab.py) describe the SDK interfaces. Device commissioning, trigger alignment, strobe timing, overrun handling and watchdog response still require physical testing.
