# Contributing

Start with a reproducible inspection problem. Include the input geometry, expected output, observed error and the smallest shareable example. Use generated samples if the original product or process is confidential.

For a new method, document its assumptions and failure modes. Implement a deterministic score and location in `openinspect/runtime.py` and add any training logic to `openinspect/search.py`. Keep the exported runner independent of the training package.

Preserve failing fixtures when fixing regressions. Change existing samples only to correct a documented data error. Add separate cases for additional variation.

Run `python -m unittest discover -s tests -v` and `python tools/check_demo.py`. If the runner changes, regenerate the published connector example and verify the exported file matches the runtime source. Include failed studies when reporting benchmark improvements. Do not tune against a previously reported test group and present it as new evidence.

Never commit camera credentials, factory exports, identifiable production images or proprietary weights.
