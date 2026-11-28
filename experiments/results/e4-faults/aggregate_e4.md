## E4c: sudo state deletion

- Same call from a non-root account rejected: sudo.RequireSudo
- Ciphertext in state after killStorage: no; record metadata still in state: yes
- All 11 finalized block hashes up to the storing block unchanged: yes
- Storing block body still contains the ciphertext: yes
- Deletion recorded on-chain as sudo(killStorage) in block 14, signed by the sudo key: yes; Sudid result: Ok

## E4b: authority faults (60 s outage under 10 tx/s)

| case | reps | blocks/slot before | blocks/slot during fault | blocks finalized during fault | max finality lag (blocks) | recovery after restart (s) | tx success | worst tx finality (s) |
|---|---|---|---|---|---|---|---|---|
| N=3 f=1 (f < N/3: no) | 3 | 1.01 ± 0.00 | 0.71 ± 0.00 | 0.0 ± 0.0 | 9.3 ± 0.6 | 5.0 ± 0.9 | 1.000 ± 0.000 | 79.3 ± 2.0 |
| N=5 f=1 (f < N/3: yes) | 3 | 1.02 ± 0.01 | 0.82 ± 0.01 | 7.7 ± 0.6 | 3.0 ± 0.0 | 0.7 ± 0.4 | 1.000 ± 0.000 | 25.9 ± 0.3 |
| N=5 f=2 (f < N/3: no) | 3 | 1.02 ± 0.01 | 0.61 ± 0.01 | 0.0 ± 0.0 | 8.0 ± 0.0 | 5.0 ± 1.0 | 1.000 ± 0.000 | 79.4 ± 0.3 |
| N=7 f=2 (f < N/3: yes) | 3 | 1.02 ± 0.01 | 0.69 ± 0.12 | 6.3 ± 0.6 | 3.0 ± 0.0 | 0.4 ± 0.3 | 1.000 ± 0.000 | 31.9 ± 0.2 |
| N=7 f=3 (f < N/3: no) | 3 | 1.01 ± 0.01 | 0.61 ± 0.10 | 0.0 ± 0.0 | 8.0 ± 1.0 | 5.6 ± 0.7 | 1.000 ± 0.000 | 80.1 ± 0.4 |

## E4a: availability at ~2x capacity (400 tx/s for 60 s, 3 authorities)

| load sent to | reps | loaded node RPC p50, idle (ms) | loaded node RPC p50 (ms) | loaded node RPC p95 (ms) | other nodes RPC p95 (ms) | loaded node RPC timeouts | longest gap between blocks (s) | max finality lag (blocks) | throughput (TPS) | tx rejected by RPC |
|---|---|---|---|---|---|---|---|---|---|---|
| single endpoint | 3 | 1.5 ± 0.1 | 0.8 ± 0.1 | 1.4 ± 0.1 | 1.1 ± 0.0 | 0.0 ± 0.0 | 10.8 ± 6.4 | 3.3 ± 0.6 | 218.2 ± 25.6 | 0 ± 0 |
| all endpoints | 3 | 1.5 ± 0.0 | 0.9 ± 0.0 | 1.5 ± 0.0 | 1.3 ± 0.1 | 0.0 ± 0.0 | 7.2 ± 0.1 | 3.0 ± 0.0 | 149.9 ± 12.6 | 0 ± 0 |

