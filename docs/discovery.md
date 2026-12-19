# What can visual grouping recover?

OpenInspect groups REVIEW images to help an operator inspect recurring visual responses. The groups do not carry defect names. The operator must determine whether a group has a common cause.

## Algorithm

1. Use the same registered inspection crop and response map that produced the decision. Find the connected component containing the peak at 60% of that peak response. Center the descriptor on the component centroid to reduce sensitivity to where the maximum falls along a ridge.
2. Downsample 32 and 80 pixel grayscale neighborhoods to 8 × 8 cells. Mean-center and normalize each. Add a normalized 10 × 10 response patch with weight 1.5. Normalize the combined 228 values.
3. Compare with the first member of each existing group using cosine similarity. Assign to the nearest group at or above 0.78 by default. Otherwise create a new group. IDs remain fixed within a database. The method is sensitive to arrival order, imaging scale, thresholds and the first representative. Search cost grows linearly with group count.
4. Keep QA labels separate. Neither grouping nor feedback updates the inspection recipe. Previews circle the strongest pixel. A response component is not a calibrated defect boundary.

## Two experiments

| Study | Reviewed images | Groups | Pairs grouped together | Same-label pairs recovered | Pair precision | Pair recall |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Generated connector stream](../benchmarks/discovery/connectors.json) | 38 | 4 | 202 | 202 / 266 | 100% | 75.9% |
| [Magnetic tiles](../benchmarks/discovery/tiles.json) | 23 | 15 | 15 | 3 / 42 | 20% | 7.1% |

Pair precision counts how many grouped pairs share the source label. Pair recall counts how many same-label pairs share a group. Each unordered pair of distinct reviewed images counts once. Neither metric includes unflagged defects. Both metrics depend on the class mix.

**Connectors.** The synthetic stream contains 161 accepted good images, 38 flagged defects and one rejected dark frame. Eleven bridges formed one group, seven pits formed one group and 20 missing contacts split into groups of 16 and four. The descriptor was refined after seeing fragmentation on this development stream. These are regression results on generated data. [Explore the shift](https://listenmudasir.github.io/OpenInspect/monitor.html) or [inspect the line comparison](../benchmarks/discovery/shift.json).

**Magnetic tiles.** We reconstructed the responses for the 23 flagged images in the [held learned study](learned.md). Each peak and score was checked against the recorded CSV before grouping. Processing followed CSV order, which lists good images first and is not a production timeline. Six false calls share the source label MT_Free. Only three of 15 grouped pairs matched a label, including two pairs of good images. The detector often responded outside the defect mask. Groups on this dataset are unreliable for identifying defect families. No held recipe was exported or approved.

## Reproduction

```sh
python -m tools.shadow_demo runs/new-shift --snapshot runs/shift.html
python -m openinspect.monitor report runs/new-shift/demo.db
python -m tools.discovery_audit data/tiles runs/encoder.onnx ../tiles
```

The final command requires the [original tile split and matching encoder](learned.md). It checks the recorded encoder digest and stops if features produce a different peak or a score difference above 0.00001. The generator and tile audit join labels only after assignments. No employer data or third-party images are included in the demo.
