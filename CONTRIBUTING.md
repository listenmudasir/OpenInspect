# Contributing

Start with a reproducible inspection problem. Include the input geometry, expected output, observed error and the smallest shareable example. Use generated samples if the original product or process is confidential.

For a new method, document its assumptions and failure modes. Implement a deterministic score and location in `openinspect/runtime.py` and add any training logic to `openinspect/search.py`. Keep the exported runner independent of the training package.

Preserve failing fixtures when fixing regressions. Change existing samples only to correct a documented data error. Add separate cases for additional variation.

Run `python -m unittest discover -s tests -v` and `python tools/check_demo.py`. If the runner changes, regenerate the published connector example and verify the exported file matches the runtime source. Include failed studies when reporting benchmark improvements. Do not tune against a previously reported test group and present it as new evidence.

Never commit camera credentials, factory exports, identifiable production images or proprietary weights.

## Verify benchmark changes

Run `python -m tools.audit_benchmarks` from the repository root. The audit reads each selected method's validation and test CSVs, checks decisions against the locked threshold, recomputes metrics and compares the data behind the [explorer](https://listenmudasir.github.io/OpenInspect/explore.html). No dataset download is needed.

For a new public study, include its protocol, source attribution, legal reuse constraints and limitations. Use a new folder to preserve prior results. Add an entry to `STUDIES` in `tools/audit_benchmarks.py` and run `python -m tools.audit_benchmarks --write` after inspecting the evidence. Review the generated data for sensitive filenames before publishing. Keep local studies in `runs/` and use `--study` with `--out` to generate a private report.
