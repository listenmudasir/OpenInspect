# Run independently of OpenInspect

When both validation and test meet the limits, the output includes `runner.zip` and an unpacked `runner/`. The runner uses Python, NumPy and OpenCV. It does not need the training repository or an internet connection to inspect images after installation.

## Inspect a folder

```sh
cd runs/batch/runner
python -m pip install -r requirements.txt
python inspect_image.py /path/to/captures --overlays /path/to/review > decisions.jsonl
```

For a paired recipe add `--references /path/to/templates`. Each template must have exactly the same filename as its corresponding input. You can also pass a single file as the input. Use complete, immutable files and a separate output directory.

The program checks the model checksum and expected geometry. It processes supported files in lexical order in a single flat directory. It does not check for missing camera triggers. Reconcile the JSON records against your acquisition manifest. Reject unknown or incomplete runs before taking any action.

| Exit | Meaning |
| --- | --- |
| 0 | All processed files scored CLEAR. |
| 2 | At least one REVIEW and no detected input errors. |
| 1 | Invalid setup or an input error. A partial output file can exist. |
| Other | Execution was interrupted or failed. Investigate before relying on output. |

Valid JSON records contain the image filename, recipe ID, score, threshold, peak coordinates, decision and read-plus-score time. A failing image produces an ERROR record with the cause when possible. The overlay folder receives markers for REVIEW cases. Preserve original images to investigate missed defects.

## Reproduce the export

```sh
python tools/replay.py data/connectors runs/batch
```

The recipe ID is the first 16 hexadecimal characters of the SHA-256 digest of `recipe.json`. That file includes the parameter checksum. Exports use fixed archive timestamps and sorted entries. Compare two runs in the same environment with `python tools/check_repeat.py runs/a runs/b`. This compares all result fields except measured timings, including the configured latency limit, and checks the exported bytes.

The script unpacks the trusted runner into a temporary directory, runs it as an independent process and checks every decision and peak location against `test.csv`. Only run packages from trusted sources. The checksum detects mismatched parameters and does not authenticate the package.

## Before a plant trial

1. Confirm identical camera geometry, exposure, lighting, image bit depth and reference mapping. A flat-frame rejection is only a basic guard.
2. Run alongside the current quality process. Keep the existing operator or controller responsible for disposition. Verify known defects and acceptable samples at the start of each shift.
3. Measure acquisition, trigger loss, transfer, scoring, communication and actuation time on target hardware. Size queues separately.
4. Recheck every important defect family by lot. Investigate false calls and escapes with independent labels. Freeze the model and maintain rollback copies.

Keep private images, file paths, references, reports and learned parameters within the organization. Even a fixed-view runner may contain a product reference image.

[Return to the project](../README.md)
