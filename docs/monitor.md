# Run a local shadow inspection station

[Explore the read-only shift](https://listenmudasir.github.io/OpenInspect/monitor.html) · [Recorded results](../benchmarks/discovery/shift.json) · [Grouping experiment](discovery.md)

A station consumes a sequence of completed image files, scores each capture with an approved recipe, saves evidence in SQLite and groups review images by appearance. Operators can record a separate QA assessment. Run it beside the existing inspection process. It has no camera trigger, PLC output or authority to release parts.

## Try the complete workflow

From the repository root in a Python 3.10+ virtual environment, run the following.

```sh
python -m pip install .
python -m tools.shadow_demo runs/shift --serve
```

The [generator](../tools/shadow_demo.py) creates 200 new synthetic captures, injects missing contacts and one invalid frame, processes them with the starter recipe, replays the evidence and opens the local monitor. Use a fresh folder. To reopen the station, run `openinspect-monitor serve runs/shift/demo.db`. Stop the server with Ctrl+C.

1. Select **Press A**. The last two blocks of 50 scored parts have 4 and 21 review calls. Select **Group G03** to inspect examples of the newly recurring response.
2. Choose a part, check the highlighted crop and save your assessment with a name and reason. Try a correction. The original decision stays visible and both assessments remain in history.
3. Reset the filters, choose **Press B** and select **ERROR**. The invalid image has no valid score. It stays outside the review-rate denominator.
4. Use **Export JSON** for the current table selection. Use the CLI export below for all rows and review revisions.

The hosted example is a static snapshot with no writable endpoints. Only the local version accepts reviews.

## Initialize a station for your product

[Prepare a study](data.md) first. Review its validation and test results, mark configuration, optical setup and [failure policy](deployment.md#failure-handling). Install the learned extra if needed. Independently approve one trusted runner before initialization.

```sh
openinspect-monitor init runs/cell.db --runner runs/study/runner.zip --approved-by "QA operator" --similarity 0.78 --timeout-ms 1000
openinspect-monitor serve runs/cell.db
```

Replace the example identity and deadline with site-specific values. Initialization refuses existing files, unqualified recipes, mismatched parameter checksums and a runner source different from the installed runtime. OpenInspect loads the embedded parameters with its installed code. Only load trusted archives. Checksums detect changes but do not authenticate a supplier. Back up the exact software version alongside the database.

Station startup recomputes the two confidence bounds from the test counts embedded in the runner. A legacy archive without those counts cannot be approved or resumed with this release. Retain its original software and database for historical audit. Re-run the study using the current release and create a fresh station after approval. Do not edit a prior recipe to pass this check.

A database holds one recipe, its ZIP, digest, approval name, approval time and operating settings. Use a new database for a new recipe. To revert, stop the producer, reconcile all outstanding IDs and restart against a previously approved database with its matching runtime. Never switch recipes while a producer is active. The local names are self-declared audit annotations. They are not authenticated signatures or enforced role separation.

## Feed a station from an acquisition process

In a second terminal, supply one UTF-8 JSON object per line. Finish writing each frame before sending its record. Paths resolve relative to the capture root and must stay inside it. Use unique capture IDs, even when imaging the same physical part more than once.

```json
{"part":"A-184-01","capture":"2026-01-12T08:29:00Z","line":"Press A","lot":"L-44","image":"frames/A-184-01.png"}
```

Use these five string fields exactly. Paired recipes additionally require `"reference":"templates/A-184-01.png"`. Include a time zone. The station normalizes timestamps to UTC. The producer must reconcile camera triggers and part IDs, enforce acquisition deadlines and restrict files to trusted camera output. Supply complete, immutable files up to 64 MiB each.

```sh
openinspect-monitor ingest runs/cell.db --root captures --input shift.jsonl > results.jsonl
```

Omit `--input` to keep the process reading standard input. The model loads once. One JSON response is flushed per input line after the database transaction commits. The worker processes one request at a time. Use one ordered producer per station, wait for acknowledgments and cap upstream queues. Do not put the database on a network share.

| Condition | Behavior |
| --- | --- |
| Valid score | Persist CLEAR or REVIEW, evidence and any visual group in one transaction. |
| Missing, corrupt, badly aligned or late image | Persist ERROR with the cause. No pattern is created. |
| Identical ID, metadata and bytes | Return the original result with `replayed: true`. No additional part is counted. |
| Conflicting ID, malformed request or missing metadata | Return ERROR with `unrecorded: true`. Reconcile the producer log. No existing event is replaced. |
| Storage failure, connection loss, silence or interrupted worker | Treat the outcome as unknown. Stop ingestion, reconcile the database and retry the exact input only after recovery. |

Exit 1 signals at least one error or a stopped worker. Exit 0 means the input stream finished without errors and may include REVIEW. Inspect every result. A retry cannot clear a previous error. Assign a linked new capture ID for a physical reinspection. Use [roster reconciliation](reconciliation.md) to identify absent expected records and byte-identical frames under different IDs. This depends on an independent record of what should have arrived.

For file ingestion, the deadline covers reading, scoring, preview generation, matching and waiting for the write lock, up to the pre-insert check. It excludes trigger handling, producer delay, final database writes, commit and response delivery. It cannot interrupt a hung call. Require an independent supervisor. Never wire this output directly to equipment.

## Monitoring rules

The dashboard refreshes every five seconds, pausing during edits. It takes the latest 500 events ordered by capture time, breaking ties by insertion sequence. Line and lot filters narrow that window. Table search, group and decision filters only change the inspection list. Group counts and first appearances refer to the current selection.

- Review rate is REVIEW divided by CLEAR plus REVIEW. Input errors are separate. A line needs 100 scored parts for an alert comparison.
- The latest 50 scored parts are compared with the preceding 50 on the same line. An increase of at least five reviews triggers a rate alert. A group seen at least three times after zero appearances in the previous block triggers a recurrence alert.
- These are exploratory rules. They do not establish statistical significance, process capability or a root cause. A change in product mix, lens focus or lighting can affect the counts.
- False calls and misses use the latest human label on scored records. Uncertain or unlabeled parts are excluded from QA counts. Review a representative sample of CLEAR parts as well. Reviewing only flagged parts cannot estimate escape rates.

## Audit, backup and data handling

```sh
openinspect-monitor report runs/cell.db
openinspect-monitor export runs/cell.db > records.jsonl
openinspect-monitor snapshot runs/cell.db --out runs/shift.html
openinspect-monitor backup runs/cell.db --out runs/cell-backup.db
openinspect-monitor verify runs/cell-backup.db
```

**Report** emits per-line counts, median scores and comparison signals from the latest 500 events. **Export** includes all requests, timestamps, digests, results and review history without image bytes. **Snapshot** embeds preview images and the latest labels for the dashboard window. **Backup** takes a consistent SQLite copy including raw evidence. **Verify** checks database integrity, recipe and image hashes, then replays scored decisions, peaks and visual group assignments. It counts ERROR records separately and cannot recreate missing inputs or historical timeouts.

Keep the monitor on loopback and use a restricted workstation account. Protect the printed session URL, database, temporary WAL files, logs, backups and snapshots. The browser service is single-site and has no enterprise authentication. It stores original images and templates indefinitely. Set a retention period, use protected local storage and rotate databases at approved boundaries. Validate a backup before retiring old evidence under your site's procedure. There is no automatic purge or disk-space alarm. Large archives and many distinct groups require load testing.

Before a pilot, test recovery after power loss, disk exhaustion, clock errors, out-of-order triggers, sustained overload and camera disconnection on the target machine. See the [remaining milestones](roadmap.md).
