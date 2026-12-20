# Run independently of OpenInspect

When the selected candidate meets validation limits and the locked test meets recall, false-call, latency and one-sided 95% exact Clopper–Pearson confidence bounds, the output includes `runner.zip` and an unpacked `runner/`. The bounds are image-level unless the study supplies physically independent groups. The runner uses Python, NumPy and OpenCV. It does not need the training repository or an internet connection to inspect images after installation.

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

## Failure handling

**An ERROR, timeout or missing result must cause rejection of the affected part or a line stop.** Never reuse an earlier CLEAR. If part identity is uncertain, stop and reconcile the affected sequence. A REVIEW requires disposition by an authorized reviewer. In shadow mode, log the proposed disposition while the existing process retains control.

| Condition | Expected behavior |
| --- | --- |
| Missing explicit filename, corrupt input, invalid geometry or failed registration | ERROR record and exit 1 |
| Empty directory, invalid recipe or startup failure | No valid part result. Treat as failure even without a JSON record. |
| Flat or severely underexposed or overexposed image | ERROR. Check optics, exposure and lighting. |
| Late result, crashed runner, missing trigger or unmatched part ID | Discard any late decision. Reject or stop through the independent controller. |

The exposure guard rejects an intensity range below 3, at least 99.9% of pixels at or below 8, or at least 99.9% at or above 247. It checks the inspection region and, for registered captures, also the source frame. These are gross-failure checks. They cannot verify correct lighting or detect every obstructed view.

```sh
python inspect_image.py /path/to/one.png --timeout-ms 100
```

The optional per-image deadline starts before file reading and is checked after processing, including optional overlay writing. It suppresses late verdicts when control returns. It cannot interrupt a hung call. The 100 ms value illustrates usage. The study's p95 limit is a separate statistical check.

The offline runner cannot detect an omitted file during directory enumeration. A line integration must independently track every expected part, enforce a trigger-to-result watchdog and reject duplicate, late or absent responses. OpenInspect has no actuator interface or certified safety function. See the [runtime acceptance tests](roadmap.md#4-line-runtime).

## Reproduce the export

```sh
python tools/replay.py data/connectors runs/batch
```

The recipe ID is the first 16 hexadecimal characters of the SHA-256 digest of `recipe.json`. This includes the checksum of `parameters.npz`. The parameter archive stores uncompressed NumPy arrays in sorted key order with fixed timestamps and permissions. Switching between zlib and zlib-ng preserves the ID for identical serialized arrays and recipe settings. Re-exporting a recipe from the earlier compressed parameter format changes its ID once.

Use `python tools/check_repeat.py runs/a runs/b` **within the same environment**. It checks every result field except measured timings, retains the configured latency limit and compares the exports byte for byte. The outer `runner.zip` uses compression and can differ across zlib builds. Numerical library versions can also change the last digits of float32 patch memory thresholds, which changes the recipe itself.

The runner records mode `0644` for each file. When sharing a runner, make sure the destination directory permits access by the intended users. Restrict access to sensitive production parameters.

The script unpacks the trusted runner into a temporary directory, runs it as an independent process and checks every decision and peak location against `test.csv`. Only run packages from trusted sources. The checksum detects mismatched parameters and does not authenticate the package.

## Before a plant trial

1. Confirm identical camera geometry, exposure, lighting, image bit depth and reference mapping. Verify rejection of missing, shifted and invalid frames.
2. Run alongside the current quality process. Keep the existing operator or controller responsible for disposition. Verify known defects and acceptable samples at the start of each shift.
3. Measure acquisition, trigger loss, transfer, scoring, communication and actuation time on target hardware. Size queues separately.
4. Recheck every important defect family by lot. Investigate false calls and escapes with independent labels. Freeze the model and maintain rollback copies.

Keep private images, file paths, references, reports and learned parameters within the organization. Even a fixed-view runner may contain a product reference image.

[Return to the project](../README.md)
