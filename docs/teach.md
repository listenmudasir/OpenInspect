# Teach a product from good parts

Use this local application when a camera sees one repeatable view and annotated defects are scarce. It fits a separate model for each product revision. The target must have stable structure, an identifiable orientation and enough border for alignment. Freely moving objects, changing scale, independently moving components, or diffuse texture without landmarks are poor fits. For those cases see the [patch-based workflow](localize.md).

## Start the station

From the checkout with Python 3.10–3.13, run the following.

```sh
python -m pip install .
openinspect studio
```

The application opens in your browser. It serves one operator on a random loopback port. It needs no internet connection after installation. Use `openinspect studio --workspace /path/to/private/folder --no-browser` to print the local URL. Keep that URL private, use one tab and stop with Ctrl+C. The hosted GitHub Pages Studio has a different algorithm and cannot access these models.

### First run with real boards

Choose **Run VisA PCB1 example** when starting from the repository root. The application checks the [original photograph hashes](../examples/pcb1/manifest.csv), trains on eight good boards, sets the threshold on 19 others and inspects eight new images. In the recorded run it flagged two of four defective images and none of four good ones. Inspect the two misses alongside the detections. This small walkthrough and the [full experiment](../benchmarks/teach-v1/README.md) use different sample counts.

![A PCB1 response in the local application after teaching on 24 boards and calibrating on 50](assets/teach.png)

The screenshot shows a separate batch from the larger run. [VisA attribution and modifications](../NOTICE.md).

## Teach your own product

1. **Fix the view.** Lock focus, gain, exposure and lighting. Keep part scale constant. Confirm that features remain visible at 640 pixels on the longer side. Crop to a smaller repeatable field before teaching if needed. Use identical source dimensions and channel conventions throughout.
2. **Select 3–64 verified good parts.** Include expected production variation. The first capture defines orientation. A centered, asymmetric, high-contrast reference works best. Near-identical frames of the same stationary part provide weak evidence.
3. **Choose separate good parts for calibration.** Use at least 19 for a 5% target, 99 for 1% or nine for 10%. These are mathematical minima for the cutoff. Use independent parts and reserve future lots for evaluation. The tool rejects identical decoded captures across teaching and calibration. It cannot infer physical identity.
4. **Draw a rectangle on the reference.** The default spans 12–88% of width and 15–85% of height. Inspect everything relevant inside that box. Leave at least 10 working pixels of margin plus expected movement. Spatial filters also see a neighborhood around the box. The minimum area is 24 × 24 working pixels.
5. **Teach and save.** An invalid capture, ambiguous alignment or incomplete coverage blocks training. Investigate the fixture first. Never remove inconvenient samples just to lower the false-call rate. Select a saved model to resume or start a new batch.
6. **Inspect a folder selection.** Load up to 200 images per batch. Toggle reference, aligned and response views. Orange pixels exceed the threshold. Yellow marks the strongest response. Coordinates below the view refer to the original capture. The peak of a weak response is not evidence of a defect.

Use trusted 8-bit grayscale or three-channel JPEG or PNG images with 96–8192 pixels per side, up to 24 MiB per upload. Teaching and calibration together are limited to 768 MiB decoded. Avoid EXIF rotations and alpha channels. Check that all expected inputs arrived. A browser or disk failure can leave a partial batch.

### Reading results

| Result | Operator action |
| --- | --- |
| REVIEW | Investigate the flagged area and record independent QA findings. |
| NO_SIGNAL | Continue existing inspection. A missed defect is possible. |
| ERROR | Quarantine the result for investigation. Preserve the input and error. Never count it as a pass or a detected defect. |

The default workspace is `runs/teach`. Models under `models/` contain a reference photograph, learned arrays, input fingerprints and calibration scores. A SHA-256 filename identifies the saved bytes. The loader checks the digest and disables pickle. Use only a trusted workspace. The hash cannot establish who approved a model.

Under `batches/<id>/`, `records.jsonl` stores decisions, timestamp, model ID, source digest, pose, component scores, capture coordinates and elapsed decode plus score time where available. The response PNG shares its evidence ID with the record. Uploaded source files remain with the operator. Camera inputs are also saved as PNGs. Export JSON downloads the current session's records, including filtered-out rows. Restrict these files to authorized staff and define retention and backup locally.

## Physical PCB shadow trial

The public results use archived photographs. A hardware trial remains outstanding. Use a fixed camera and independently verified parts. Record lens, working distance, illumination geometry, exposure, gain, serial, software version, product revision, lot and fixture settings in the run log. Define defect families, optical resolution, sampling plan and operating limits before reviewing predictions.

1. Capture independent normal teaching and calibration images under the intended setup. The existing camera adapters supply grayscale frames. Use grayscale training inputs from the same acquisition path. Check image shape, bit depth, and contrast on a known target.
2. Start the local station with a supported adapter. For example, `openinspect studio --adapter uvc --camera 0`. For Basler or GenICam install `python -m pip install ".[cameras]"` and the relevant vendor runtime. See [hardware support](../HARDWARE_COMPATIBILITY.md). A JSON file supplied with `--settings` passes adapter-specific settings at startup. Hardware behavior is unverified.
3. Freeze the selected model. Plan unique source IDs for each view **before** acquisition. Collect repeated removals and replacements of the same part, across operators and lots where possible. In the application enter the planned ID and press **Acquire**. Verify part identity and frame freshness independently. Software grabs may return buffered frames. The station checks increasing host timestamps but cannot verify a hardware trigger or ensure the correct board was imaged.
4. Collect reference labels independently, without showing predictions to QA. Retain the signed inspection record. Use a separate CSV for joining labels. Use `none` as family for good parts. A reviewer name is descriptive and does not authenticate a signature.
5. Reconcile the saved JSONL with both CSV files. For imported files the source is the exact filename. Use unique names. Do not substitute a later view if the planned first view failed.

Example `plan.csv`

```csv
source,part,lot
J8-105-01,J8-105,A17
J8-105-02,J8-105,A17
J8-106-01,J8-106,A17
```

Example `truth.csv`

```csv
part,truth,family,reviewer
J8-105,defect,bent-pin,QA-01
J8-106,good,none,QA-02
```

```sh
openinspect-pilot runs/teach/batches/BATCH_ID/records.jsonl plan.csv truth.csv > pilot.json
```

Use the actual batch directory in place of BATCH_ID. The auditor checks one model, a consistent cutoff, unique capture hashes, planned sources, part and lot identity, and QA coverage. It reports first-planned-view counts by defect family and parts whose repeated decisions changed. A missing or errored view marks the report INCOMPLETE, suppresses confidence bounds and returns exit 1. Invalid records also return 1. A complete report is SHADOW_ONLY, even if every prediction agrees. Use independent parts for binomial bounds. Decision flips are a repeatability screen, not a full gauge R&R study.

Time trigger-to-disposition externally and validate capture order against the PLC log. No output from this program releases parts, interrupts a blocked SDK call or controls a machine. Keep factory captures and customer designs private unless publication is explicitly authorized.
