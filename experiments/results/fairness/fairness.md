## Substrate, 2 s blocks (3 nodes, off-chain records, 120 s)

| Sent (tx/s) | Runs | Processed (tx/s) | Completed (%) | Median inclusion (s) | Median finality (s) | p95 finality (s) | Largest queue (tx) | Block interval (s) |
|---|---|---|---|---|---|---|---|---|
| 10 | 3 | 10.0 ± 0.0 | 100.0 ± 0.0 | 1.04 ± 0.01 | 6.35 ± 0.06 | 7.51 ± 0.07 | 0 ± 1 | 2.00 ± 0.00 |
| 25 | 3 | 25.0 ± 0.0 | 100.0 ± 0.0 | 1.08 ± 0.00 | 6.48 ± 0.05 | 7.64 ± 0.05 | 1 ± 1 | 2.00 ± 0.00 |
| 50 | 3 | 50.0 ± 0.0 | 100.0 ± 0.0 | 1.12 ± 0.00 | 6.50 ± 0.02 | 7.67 ± 0.02 | 1 ± 2 | 2.00 ± 0.00 |
| 100 | 3 | 100.0 ± 0.0 | 100.0 ± 0.0 | 1.23 ± 0.01 | 6.56 ± 0.08 | 7.74 ± 0.03 | 0 ± 0 | 2.00 ± 0.00 |
| 200 | 3 | 200.0 ± 0.0 | 100.0 ± 0.0 | 1.45 ± 0.03 | 6.74 ± 0.10 | 7.75 ± 0.15 | 12 ± 16 | 2.00 ± 0.00 |
| 225 | 3 | 224.8 ± 0.3 | 100.0 ± 0.0 | 1.49 ± 0.02 | 6.77 ± 0.10 | 7.87 ± 0.17 | 47 ± 6 | 2.00 ± 0.00 |
| 250 | 3 | 233.0 ± 0.0 | 100.0 ± 0.0 | 4.11 ± 0.08 | 9.52 ± 0.22 | 21.12 ± 0.28 | 1999 ± 12 | 2.00 ± 0.00 |
| 300 | 3 | 187.0 ± 28.0 | 100.0 ± 0.0 | 16.62 ± 0.44 | 21.90 ± 0.39 | 48.22 ± 0.55 | 7915 ± 99 | 2.00 ± 0.00 |
| 400 | 3 | 181.9 ± 55.9 | 55.0 ± 6.2 | 19.50 ± 0.49 | 24.89 ± 0.51 | 51.05 ± 3.61 | 21835 ± 2672 | 2.00 ± 0.00 |

## Fabric node failures (4 etcdraft orderers, 60 s at 10 tx/s)

| Nodes stopped | Within limit? | Runs | Blocks committed during failure | Longest gap between blocks during failure (s) | Commits resumed after restart (s) | Completed (%) | Rejected (tx) | Slowest commit (s) |
|---|---|---|---|---|---|---|---|---|
| 1 of 4 orderers (follower) | Yes | 3 | 29.3 ± 0.6 | 2.1 ± 0.0 | – | 100.0 ± 0.0 | 0 ± 0 | 2.3 ± 0.0 |
| 1 of 4 orderers (leader) | Yes | 3 | 26.3 ± 0.6 | 7.2 ± 0.7 | – | 99.4 ± 0.5 | 1 ± 1 | 10.0 ± 1.4 |
| 2 of 4 orderers (incl. leader) | No | 3 | 0.0 ± 0.0 | 60.9 ± 0.0 | 15.0 ± 0.8 | 60.5 ± 1.8 | 706 ± 30 | 7.3 ± 3.9 |
| 1 of 2 peers (peer0.org2) | No | 3 | 1.0 ± 0.0 | 59.5 ± 0.2 | 3.6 ± 0.0 | 65.6 ± 0.1 | 619 ± 1 | 2.9 ± 0.1 |

## Substrate equivocating authorities (duplicate node with the same keys for 60 s, 10 tx/s)

| Equivocating | Runs | Blocks finalized while equivocating | Largest finality lag (blocks) | Slots with two blocks (seen by honest nodes) | GRANDPA rounds with a detected vote equivocation | Heights compared | Mismatches | Completed (%) | Slowest finality (s) |
|---|---|---|---|---|---|---|---|---|---|
| 1 of 5 | 3 | 10.0 ± 0.0 | 3.0 ± 0.0 | 1.3 ± 0.6 | 2.0 ± 0.0 | 43 ± 1 | 0 | 100.0 ± 0.0 | 20.0 ± 0.0 |
| 2 of 7 | 3 | 9.7 ± 0.6 | 3.0 ± 0.0 | 2.7 ± 1.2 | 0.3 ± 0.6 | 42 ± 0 | 0 | 100.0 ± 0.0 | 20.1 ± 0.0 |

## Fabric on 4 etcdraft orderers (matched setting, off-chain records, 120 s)

| Sent (tx/s) | Runs | Processed (tx/s) | Completed (%) | Median commit (s) | p95 commit (s) |
|---|---|---|---|---|---|
| 50 | 3 | 50.0 ± 0.0 | 100.0 ± 0.0 | 1.16 ± 0.00 | 2.06 ± 0.00 |
| 200 | 3 | 200.3 ± 0.0 | 100.0 ± 0.0 | 1.47 ± 0.00 | 2.37 ± 0.00 |

