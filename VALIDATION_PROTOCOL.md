# Validation Protocol

## Dataset integrity

- Separate fit, validation and test data.
- Split by physical group when identity is available.
- Reject duplicate captures and cross-split groups.
- Mark unreviewed samples as uncertain, not acceptable.

## Recipe selection

Fit candidate references and parameters. Tune on validation only. Lock the selected method and threshold before test scoring.

## Mandatory gates

The locked independent test run must meet the configured recall, false-call and latency requirements. Detection export also requires a one-sided 95% exact Clopper–Pearson lower bound for recall at or above the recall target and upper bound for false calls at or below the false-call target. Report the point rates, bounds, denominators and confidence level.

The binomial bounds assume independent observations. Repeated images or crops of one physical part are not independent parts; group splits and report part-level or otherwise cluster-aware evidence for production qualification. The current public image benchmarks do not establish physical-part independence.

For orientation, zero misses need at least 29 independent defective parts to put the one-sided 95% recall lower bound above 90%; zero false calls need at least 59 independent good parts to put the upper bound below 5%. Any observed errors require larger samples.

## Shadow testing

Run beside the existing quality process. Join decisions by part ID, reconcile missing and duplicate captures and obtain independent QA labels for disagreements and a representative agreement sample.

The current software test suite validates implementation behavior only. It is not a production validation study.
