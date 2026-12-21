# Good-only PCB inspection

[Protocol, scope and limitations](README.md) · [Local application](../../docs/teach.md)

| Product | Method | Defects flagged | Good flagged | Errors | Peak hits | Recall lower | False-call upper | Shared p95 (ms) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| [pcb1](pcb1/test.json) | [difference](pcb1/lock.json) | 17/50 | 0/50 | 4 | 15/50 | 22.9% | 5.8% | 100.58 |
| [pcb1](pcb1/test.json) | [variation](pcb1/lock.json) | 38/50 | 2/50 | 4 | 30/50 | 64.0% | 12.1% | 100.58 |
| [pcb1](pcb1/test.json) | [multiscale](pcb1/lock.json) | 39/50 | 2/50 | 4 | 31/50 | 66.2% | 12.1% | 100.58 |
| [pcb2](pcb2/test.json) | [difference](pcb2/lock.json) | 30/50 | 0/50 | 4 | 25/50 | 47.4% | 5.8% | 92.56 |
| [pcb2](pcb2/test.json) | [variation](pcb2/lock.json) | 32/50 | 1/50 | 4 | 25/50 | 51.4% | 9.1% | 92.56 |
| [pcb2](pcb2/test.json) | [multiscale](pcb2/lock.json) | 34/50 | 2/50 | 4 | 28/50 | 55.5% | 12.1% | 92.56 |
| [pcb3](pcb3/test.json) | [difference](pcb3/lock.json) | 10/50 | 3/51 | 3 | 4/50 | 11.3% | 14.5% | 75.54 |
| [pcb3](pcb3/test.json) | [variation](pcb3/lock.json) | 6/50 | 2/51 | 3 | 5/50 | 5.4% | 11.8% | 75.54 |
| [pcb3](pcb3/test.json) | [multiscale](pcb3/lock.json) | 11/50 | 2/51 | 3 | 9/50 | 12.9% | 11.8% | 75.54 |
| [pcb4](pcb4/test.json) | [difference](pcb4/lock.json) | 14/50 | 0/51 | 0 | 11/50 | 17.8% | 5.7% | 89.43 |
| [pcb4](pcb4/test.json) | [variation](pcb4/lock.json) | 16/50 | 0/51 | 0 | 14/50 | 21.2% | 5.7% | 89.43 |
| [pcb4](pcb4/test.json) | [multiscale](pcb4/lock.json) | 29/50 | 0/51 | 0 | 26/50 | 45.4% | 5.7% | 89.43 |
