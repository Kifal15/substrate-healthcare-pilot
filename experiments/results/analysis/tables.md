# Consolidated results

All values are mean ± sample SD across repetitions; each run used a fresh chain or network.

## Environment

```
date: 2026-10-18T22:25:52+08:00
commit: 58eb3b7dbf5a52fdd79b2df737647dbc01eb0f5e
rustc: 
node: solochain-template-node 0.1.0-58eb3b7dbf5
CPU(s):                                  20
Model name:                              Intel(R) Xeon(R) CPU E5-2630 v4 @ 2.20GHz
Thread(s) per core:                      2
Core(s) per socket:                      10
Socket(s):                               1
               total        used        free      shared  buff/cache   available
Mem:              23           0          22           0           0          22
Linux KifalPC 6.18.54.1-microsoft-standard-WSL2 #1 SMP PREEMPT_DYNAMIC Tue Oct  6 19:13:07 UTC 2026 x86_64 x86_64 x86_64 GNU/Linux
WSL2 Ubuntu 24.04 (20 vCPU, 23 GB), chrony (maxslewrate 500 ppm, makestep 0.5 -1)
```

## Run inventory

| experiment | runs |
|---|---|
| E1 Substrate rate sweep | 105 |
| E4 faults + overload | 21 |
| E5 + E1b fixed + capacity | 46 |
| E6 network delay | 27 |
| Fabric baseline | 69 |
| Fabric Caliper cross-check | 3 |
| **total** | **271** |

Worst per-run clock drift across 268 runs: 0.0010 %.

# E1 (+ finer curve): throughput and latency, Substrate

| N | offered TPS | reps | throughput TPS | success | inclusion p50 (s) | finality p50 (s) | finality p95 (s) | block size (B) | fullness | max backlog |
|---|---|---|---|---|---|---|---|---|---|---|
| 3 | 10 | 5 | 10.0 ± 0.0 | 1.000 ± 0.000 | 3.06 ± 0.02 | 16.42 ± 0.03 | 19.19 ± 0.04 | 13395 ± 0 | 0.0409 ± 0.0000 | 0 ± 0 |
| 3 | 25 | 5 | 25.0 ± 0.0 | 1.000 ± 0.000 | 3.16 ± 0.01 | 16.51 ± 0.05 | 19.27 ± 0.04 | 33196 ± 0 | 0.1021 ± 0.0000 | 0 ± 0 |
| 3 | 50 | 5 | 50.0 ± 0.0 | 1.000 ± 0.000 | 3.27 ± 0.00 | 16.61 ± 0.07 | 19.37 ± 0.06 | 66196 ± 0 | 0.2043 ± 0.0000 | 0 ± 0 |
| 3 | 100 | 5 | 100.0 ± 0.0 | 1.000 ± 0.000 | 3.44 ± 0.03 | 16.78 ± 0.01 | 19.62 ± 0.06 | 132196 ± 0 | 0.4086 ± 0.0000 | 0 ± 0 |
| 3 | 200 | 5 | 200.0 ± 0.0 | 1.000 ± 0.000 | 3.70 ± 0.02 | 17.26 ± 0.15 | 20.13 ± 0.14 | 264739 ± 0 | 0.8172 ± 0.0000 | 1 ± 1 |
| 3 | 225 | 5 | 225.0 ± 0.0 | 1.000 ± 0.000 | 3.82 ± 0.06 | 17.42 ± 0.07 | 20.35 ± 0.09 | 297882 ± 0 | 0.9193 ± 0.0000 | 1 ± 1 |
| 3 | 250 | 5 | 216.2 ± 28.1 | 1.000 ± 0.000 | 7.14 ± 0.11 | 20.63 ± 0.14 | 31.59 ± 0.64 | 287124 ± 37501 | 0.8859 ± 0.1158 | 1958 ± 44 |
| 3 | 300 | 5 | 170.4 ± 22.9 | 0.993 ± 0.014 | 15.91 ± 1.37 | 29.66 ± 1.48 | 78.81 ± 13.52 | 228695 ± 27553 | 0.7053 ± 0.0850 | 7801 ± 139 |
| 3 | 400 | 5 | 119.8 ± 11.3 | 0.519 ± 0.064 | 18.42 ± 3.42 | 31.87 ± 3.39 | 65.34 ± 7.12 | 164766 ± 14642 | 0.5083 ± 0.0451 | 24449 ± 2599 |
| 5 | 10 | 5 | 10.0 ± 0.0 | 1.000 ± 0.000 | 3.06 ± 0.03 | 16.41 ± 0.05 | 19.19 ± 0.05 | 13395 ± 0 | 0.0409 ± 0.0000 | 0 ± 0 |
| 5 | 25 | 5 | 25.0 ± 0.0 | 1.000 ± 0.000 | 3.17 ± 0.01 | 16.55 ± 0.03 | 19.29 ± 0.03 | 33196 ± 0 | 0.1021 ± 0.0000 | 0 ± 0 |
| 5 | 50 | 5 | 50.0 ± 0.0 | 1.000 ± 0.000 | 3.32 ± 0.01 | 16.70 ± 0.06 | 19.46 ± 0.06 | 66196 ± 0 | 0.2043 ± 0.0000 | 0 ± 0 |
| 5 | 100 | 5 | 100.0 ± 0.0 | 1.000 ± 0.000 | 3.50 ± 0.01 | 16.81 ± 0.03 | 19.70 ± 0.05 | 132196 ± 0 | 0.4086 ± 0.0000 | 1 ± 1 |
| 5 | 200 | 5 | 200.0 ± 0.0 | 1.000 ± 0.000 | 3.79 ± 0.07 | 17.40 ± 0.10 | 20.20 ± 0.08 | 264739 ± 0 | 0.8172 ± 0.0000 | 1 ± 1 |
| 5 | 400 | 5 | 176.9 ± 19.1 | 0.829 ± 0.141 | 47.15 ± 7.04 | 69.05 ± 4.50 | 150.45 ± 10.81 | 322521 ± 2131 | 0.9948 ± 0.0067 | 22994 ± 1784 |
| 7 | 10 | 5 | 10.0 ± 0.0 | 1.000 ± 0.000 | 3.08 ± 0.02 | 16.44 ± 0.05 | 19.21 ± 0.05 | 13395 ± 0 | 0.0409 ± 0.0000 | 0 ± 0 |
| 7 | 25 | 5 | 25.0 ± 0.0 | 1.000 ± 0.000 | 3.18 ± 0.01 | 16.51 ± 0.02 | 19.30 ± 0.04 | 33196 ± 0 | 0.1021 ± 0.0000 | 0 ± 0 |
| 7 | 50 | 5 | 50.0 ± 0.0 | 1.000 ± 0.000 | 3.33 ± 0.01 | 16.70 ± 0.05 | 19.45 ± 0.04 | 66196 ± 0 | 0.2043 ± 0.0000 | 0 ± 0 |
| 7 | 100 | 5 | 100.0 ± 0.0 | 1.000 ± 0.000 | 3.52 ± 0.01 | 16.85 ± 0.01 | 19.72 ± 0.04 | 132196 ± 0 | 0.4086 ± 0.0000 | 0 ± 0 |
| 7 | 200 | 5 | 200.0 ± 0.0 | 1.000 ± 0.000 | 3.94 ± 0.05 | 17.51 ± 0.09 | 20.34 ± 0.10 | 264739 ± 0 | 0.8172 ± 0.0000 | 0 ± 1 |
| 7 | 400 | 5 | 154.6 ± 18.5 | 0.749 ± 0.084 | 45.14 ± 14.09 | 58.70 ± 14.27 | 149.57 ± 9.11 | 213651 ± 23960 | 0.6589 ± 0.0738 | 25274 ± 2569 |

# E3: machine benchmark

```
2026-10-18 22:25:52 Running machine benchmarks...    
2026-10-18 22:26:25 
+----------+-----------------------+-------------+--------------+-------------------+
| Category | Function              | Score       | Minimum      | Result            |
+===================================================================================+
| CPU      | BLAKE2-256            | 832.39 MiBs | 1000.00 MiBs | ❌ Fail ( 83.2 %) |
|----------+-----------------------+-------------+--------------+-------------------|
| CPU      | BLAKE2-256-Parallel-8 | 667.68 MiBs | 1000.00 MiBs | ❌ Fail ( 66.8 %) |
|----------+-----------------------+-------------+--------------+-------------------|
| CPU      | SR25519-Verify        | 390.83 KiBs | 637.62 KiBs  | ❌ Fail ( 61.3 %) |
|----------+-----------------------+-------------+--------------+-------------------|
| Memory   | Copy                  | 8.49 GiBs   | 11.49 GiBs   | ❌ Fail ( 73.9 %) |
|----------+-----------------------+-------------+--------------+-------------------|
| Disk     | Seq Write             | 329.08 MiBs | 950.00 MiBs  | ❌ Fail ( 34.6 %) |
|----------+-----------------------+-------------+--------------+-------------------|
| Disk     | Rnd Write             | 103.96 MiBs | 420.00 MiBs  | ❌ Fail ( 24.8 %) |
+----------+-----------------------+-------------+--------------+-------------------+
From 6 benchmarks in total, 0 passed and 6 failed (10% fault tolerance).    
2026-10-18 22:26:25 The hardware fails to meet the requirements    
2026-10-18 22:26:25 Ignoring error since --allow-fail is set: UnmetRequirement
```

# E4: authority faults, availability, sudo

### E4c: sudo state deletion

- Same call from a non-root account rejected: sudo.RequireSudo
- Ciphertext in state after killStorage: no; record metadata still in state: yes
- All 11 finalized block hashes up to the storing block unchanged: yes
- Storing block body still contains the ciphertext: yes
- Deletion recorded on-chain as sudo(killStorage) in block 14, signed by the sudo key: yes; Sudid result: Ok

### E4b: authority faults (60 s outage under 10 tx/s)

| case | reps | blocks/slot before | blocks/slot during fault | blocks finalized during fault | max finality lag (blocks) | recovery after restart (s) | tx success | worst tx finality (s) |
|---|---|---|---|---|---|---|---|---|
| N=3 f=1 (f < N/3: no) | 3 | 1.01 ± 0.00 | 0.71 ± 0.00 | 0.0 ± 0.0 | 9.3 ± 0.6 | 5.0 ± 0.9 | 1.000 ± 0.000 | 79.3 ± 2.0 |
| N=5 f=1 (f < N/3: yes) | 3 | 1.02 ± 0.01 | 0.82 ± 0.01 | 7.7 ± 0.6 | 3.0 ± 0.0 | 0.7 ± 0.4 | 1.000 ± 0.000 | 25.9 ± 0.3 |
| N=5 f=2 (f < N/3: no) | 3 | 1.02 ± 0.01 | 0.61 ± 0.01 | 0.0 ± 0.0 | 8.0 ± 0.0 | 5.0 ± 1.0 | 1.000 ± 0.000 | 79.4 ± 0.3 |
| N=7 f=2 (f < N/3: yes) | 3 | 1.02 ± 0.01 | 0.69 ± 0.12 | 6.3 ± 0.6 | 3.0 ± 0.0 | 0.4 ± 0.3 | 1.000 ± 0.000 | 31.9 ± 0.2 |
| N=7 f=3 (f < N/3: no) | 3 | 1.01 ± 0.01 | 0.61 ± 0.10 | 0.0 ± 0.0 | 8.0 ± 1.0 | 5.6 ± 0.7 | 1.000 ± 0.000 | 80.1 ± 0.4 |

### E4a: availability at ~2x capacity (400 tx/s for 60 s, 3 authorities)

| load sent to | reps | loaded node RPC p50, idle (ms) | loaded node RPC p50 (ms) | loaded node RPC p95 (ms) | other nodes RPC p95 (ms) | loaded node RPC timeouts | longest gap between blocks (s) | max finality lag (blocks) | throughput (TPS) | tx rejected by RPC |
|---|---|---|---|---|---|---|---|---|---|---|
| single endpoint | 3 | 1.5 ± 0.1 | 0.8 ± 0.1 | 1.4 ± 0.1 | 1.1 ± 0.0 | 0.0 ± 0.0 | 10.8 ± 6.4 | 3.3 ± 0.6 | 218.2 ± 25.6 | 0 ± 0 |
| all endpoints | 3 | 1.5 ± 0.0 | 0.9 ± 0.0 | 1.5 ± 0.0 | 1.3 ± 0.1 | 0.0 ± 0.0 | 7.2 ± 0.1 | 3.0 ± 0.0 | 149.9 ± 12.6 | 0 ± 0 |

# E5 (+ E1b): on-chain vs off-chain, capacity per operation, erasure, crypto

### E5a: fixed rate (5 tx/s, 120 s)

| mode | reps | success | throughput TPS | inclusion p50 (s) | finality p50 (s) | finality p95 (s) | extrinsic (B) | block size (B) | DB growth / record (B) |
|---|---|---|---|---|---|---|---|---|---|
| offchain | 5 | 1.000 ± 0.000 | 5.00 ± 0.00 | 2.96 ± 0.07 | 16.31 ± 0.07 | 19.07 ± 0.06 | 231 ± 0 | 6,795 ± 0 | 8,892 ± 14 |
| onchain-1024 | 5 | 1.000 ± 0.000 | 5.00 ± 0.00 | 2.96 ± 0.05 | 16.39 ± 0.12 | 19.15 ± 0.12 | 1,197 ± 0 | 34,395 ± 0 | 12,849 ± 74 |
| onchain-4096 | 5 | 1.000 ± 0.000 | 5.00 ± 0.00 | 2.94 ± 0.03 | 16.36 ± 0.06 | 19.11 ± 0.05 | 4,269 ± 0 | 124,606 ± 3,340 | 22,486 ± 68 |
| onchain-16384 | 5 | 1.000 ± 0.000 | 5.00 ± 0.00 | 3.01 ± 0.07 | 16.41 ± 0.11 | 19.19 ± 0.12 | 16,561 ± 0 | 473,366 ± 0 | 77,473 ± 72 |
| onchain-65536 | 5 | 1.000 ± 0.000 | 5.00 ± 0.00 | 3.14 ± 0.03 | 16.51 ± 0.05 | 19.27 ± 0.05 | 65,713 ± 0 | 1,877,709 ± 0 | 286,810 ± 1,450 |

### E5b / E1b: capacity per operation (overloaded for 60 s)

| operation | reps | extrinsics / block (max) | capacity TPS | extrinsic (B) |
|---|---|---|---|---|
| transfer | 3 | 1,974 ± 0 | 329.0 ± 0.0 | 142 ± 0 |
| appointment | 3 | 1,640 ± 0 | 273.3 ± 0.0 | 179 ± 0 |
| offchain | 3 | 1,398 ± 0 | 233.0 ± 0.0 | 231 ± 0 |
| onchain-1024 | 3 | 1,422 ± 0 | 237.0 ± 0.0 | 1,197 ± 0 |
| onchain-4096 | 3 | 921 ± 0 | 153.5 ± 0.0 | 4,269 ± 0 |
| onchain-16384 | 3 | 237 ± 0 | 39.5 ± 0.0 | 16,561 ± 0 |
| onchain-65536 | 3 | 59 ± 0 | 9.8 ± 0.0 | 65,713 ± 0 |

### E5c: erasure

Record: 4096 B ciphertext, 92 B wrapped key.
Before erasure: doctor could read on-chain record: yes, off-chain record: yes; another X25519 key rejected: yes.

| after erase_record | on-chain mode | off-chain mode |
|---|---|---|
| record metadata in current state | no | no |
| ciphertext / locator in current state | no | no |
| access grant in current state | no | no |
| ciphertext in finalized block body | yes | no |
| wrapped key in finalized block body | yes | yes |
| plaintext recoverable by key holder from history | yes | no |

Recovery failure reasons: on-chain: none; off-chain: ENOENT: no such file or directory, open '/home/kifal/results/e5/main/erasure/offchain-store/a8c45982da0c9f38995ce6c34ca6b7a4ac06bb778b5a5e69e6cfcd8954909430.bin.

Historical state at the storing block still readable (until pruned): yes.

### Client-side envelope encryption cost (Node v18.19.1, median of 2000, single thread)

| ciphertext (B) | encrypt + hash (µs) | wrap key (µs) | unwrap key (µs) | verify + decrypt (µs) |
|---|---|---|---|---|
| 1,024 | 53.5 | 731.0 | 350.9 | 28.9 |
| 4,096 | 66.6 | 670.7 | 337.6 | 35.4 |
| 16,384 | 97.3 | 701.0 | 332.2 | 82.8 |
| 65,536 | 349.2 | 714.3 | 336.7 | 315.8 |

# E6: emulated network delay

### E6: one-way p2p delay x authorities (50 tx/s, 120 s, off-chain records)

| delay (ms) | N | reps | p2p TCP connect (ms) | success | throughput TPS | inclusion p50 (s) | finality p50 (s) | finality p95 (s) | block interval (s) | block interval SD (s) |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 | 3 | 3 | 0.3 ± 0.0 | 1.000 ± 0.000 | 50.0 ± 0.0 | 3.26 ± 0.00 | 16.64 ± 0.09 | 19.39 ± 0.08 | 6.000 ± 0.000 | 0.001 ± 0.000 |
| 0 | 5 | 3 | 0.3 ± 0.0 | 1.000 ± 0.000 | 50.0 ± 0.0 | 3.33 ± 0.01 | 16.74 ± 0.01 | 19.49 ± 0.03 | 6.000 ± 0.000 | 0.001 ± 0.000 |
| 0 | 7 | 3 | 0.3 ± 0.0 | 1.000 ± 0.000 | 50.0 ± 0.0 | 3.34 ± 0.01 | 16.72 ± 0.02 | 19.48 ± 0.02 | 6.000 ± 0.000 | 0.001 ± 0.000 |
| 25 | 3 | 3 | 50.6 ± 0.1 | 1.000 ± 0.000 | 50.0 ± 0.0 | 3.38 ± 0.00 | 16.85 ± 0.05 | 19.62 ± 0.05 | 6.000 ± 0.000 | 0.001 ± 0.000 |
| 25 | 5 | 3 | 50.6 ± 0.1 | 1.000 ± 0.000 | 50.0 ± 0.0 | 3.44 ± 0.02 | 16.93 ± 0.03 | 19.71 ± 0.02 | 6.000 ± 0.000 | 0.001 ± 0.000 |
| 25 | 7 | 3 | 50.7 ± 0.1 | 1.000 ± 0.000 | 50.0 ± 0.0 | 3.48 ± 0.01 | 16.89 ± 0.04 | 19.66 ± 0.04 | 6.000 ± 0.000 | 0.001 ± 0.000 |
| 100 | 3 | 3 | 200.7 ± 0.0 | 1.000 ± 0.000 | 50.0 ± 0.0 | 3.67 ± 0.01 | 17.41 ± 0.10 | 20.19 ± 0.09 | 6.000 ± 0.000 | 0.001 ± 0.000 |
| 100 | 5 | 3 | 200.7 ± 0.1 | 1.000 ± 0.000 | 50.0 ± 0.0 | 3.82 ± 0.02 | 17.45 ± 0.05 | 20.23 ± 0.07 | 6.000 ± 0.000 | 0.001 ± 0.000 |
| 100 | 7 | 3 | 200.7 ± 0.0 | 1.000 ± 0.000 | 50.0 ± 0.0 | 3.88 ± 0.02 | 17.47 ± 0.04 | 20.35 ± 0.04 | 6.000 ± 0.000 | 0.001 ± 0.000 |

# Fabric 2.5.16 baseline

### Fabric rate sweep, matched profile (off-chain records, 120 s)

| offered TPS | reps | throughput TPS | success | commit p50 (s) | commit p95 (s) | endorse p50 (s) | order p50 (s) | txs / block | block size (B) | block interval (s) | rejected | invalid | monitor errors |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 10 | 3 | 10.0 ± 0.0 | 1.000 ± 0.000 | 1.09 ± 0.00 | 2.07 ± 0.00 | 0.020 ± 0.000 | 0.007 ± 0.000 | 20 ± 0 | 113,689 ± 34 | 2.06 ± 0.00 | 0 ± 0 | 0 ± 0 | 0 ± 0 |
| 25 | 3 | 25.0 ± 0.0 | 1.000 ± 0.000 | 1.11 ± 0.00 | 2.03 ± 0.00 | 0.018 ± 0.000 | 0.007 ± 0.000 | 51 ± 0 | 282,553 ± 415 | 2.03 ± 0.00 | 0 ± 0 | 0 ± 0 | 0 ± 0 |
| 50 | 3 | 50.0 ± 0.0 | 1.000 ± 0.000 | 1.13 ± 0.00 | 2.03 ± 0.00 | 0.015 ± 0.000 | 0.005 ± 0.000 | 100 ± 0 | 554,424 ± 223 | 2.01 ± 0.00 | 0 ± 0 | 0 ± 0 | 0 ± 0 |
| 100 | 3 | 100.1 ± 0.0 | 1.000 ± 0.000 | 1.20 ± 0.00 | 2.10 ± 0.00 | 0.012 ± 0.000 | 0.005 ± 0.000 | 200 ± 0 | 1,108,326 ± 1,332 | 2.01 ± 0.00 | 0 ± 0 | 0 ± 0 | 0 ± 0 |
| 200 | 3 | 200.3 ± 0.0 | 1.000 ± 0.000 | 1.39 ± 0.00 | 2.29 ± 0.00 | 0.013 ± 0.000 | 0.005 ± 0.000 | 400 ± 0 | 2,213,951 ± 7 | 2.01 ± 0.00 | 0 ± 0 | 0 ± 0 | 0 ± 0 |
| 400 | 3 | 400.9 ± 0.3 | 1.000 ± 0.000 | 1.79 ± 0.00 | 2.68 ± 0.00 | 0.024 ± 0.000 | 0.009 ± 0.000 | 403 ± 0 | 2,235,213 ± 1,856 | 1.00 ± 0.00 | 0 ± 1 | 0 ± 0 | 0 ± 0 |
| 600 | 3 | 607.6 ± 0.4 | 1.000 ± 0.000 | 1.65 ± 0.08 | 2.52 ± 0.13 | 0.117 ± 0.011 | 0.047 ± 0.007 | 610 ± 0 | 3,379,090 ± 4,871 | 1.00 ± 0.00 | 0 ± 0 | 0 ± 0 | 0 ± 0 |
| 800 | 3 | 554.4 ± 4.5 | 0.693 ± 0.005 | 9.25 ± 0.08 | 19.19 ± 0.68 | 0.542 ± 0.019 | 0.259 ± 0.009 | 628 ± 10 | 3,479,941 ± 61,347 | 0.98 ± 0.01 | 29,514 ± 489 | 0 ± 0 | 0 ± 0 |
| 1000 | 3 | 451.8 ± 40.2 | 0.525 ± 0.066 | 53.91 ± 4.54 | 71.74 ± 4.66 | 15.653 ± 1.468 | 14.846 ± 1.351 | 594 ± 21 | 3,289,949 ± 119,219 | 0.99 ± 0.03 | 57,040 ± 7,936 | 0 ± 0 | 0 ± 0 |

### Fabric rate sweep, default profile (off-chain records, 120 s)

| offered TPS | reps | throughput TPS | success | commit p50 (s) | commit p95 (s) | endorse p50 (s) | order p50 (s) | txs / block | block size (B) | block interval (s) | rejected | invalid | monitor errors |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 10 | 3 | 10.0 ± 0.0 | 1.000 ± 0.000 | 0.53 ± 0.01 | 0.98 ± 0.00 | 0.020 ± 0.000 | 0.007 ± 0.000 | 10 ± 0 | 56,387 ± 40 | 1.00 ± 0.00 | 0 ± 0 | 0 ± 0 | 0 ± 0 |
| 50 | 3 | 50.1 ± 0.0 | 1.000 ± 0.000 | 0.15 ± 0.00 | 0.24 ± 0.00 | 0.014 ± 0.000 | 0.005 ± 0.000 | 10 ± 0 | 56,410 ± 19 | 0.20 ± 0.00 | 0 ± 0 | 0 ± 0 | 0 ± 0 |
| 200 | 3 | 200.6 ± 0.0 | 1.000 ± 0.000 | 0.10 ± 0.00 | 0.13 ± 0.00 | 0.021 ± 0.000 | 0.006 ± 0.000 | 10 ± 0 | 56,413 ± 24 | 0.05 ± 0.00 | 0 ± 0 | 0 ± 0 | 0 ± 0 |

### Fabric fixed rate (5 tx/s, 120 s, matched profile)

| mode | reps | success | commit p50 (s) | commit p95 (s) | proposal (B) | block size (B) |
|---|---|---|---|---|---|---|
| offchain | 3 | 1.000 ± 0.000 | 1.08 ± 0.00 | 2.08 ± 0.00 | 1,430 ± 3 | 59,701 ± 630 |
| onchain-1024 | 3 | 1.000 ± 0.000 | 1.09 ± 0.00 | 2.08 ± 0.00 | 2,740 ± 2 | 83,331 ± 61 |
| onchain-4096 | 3 | 1.000 ± 0.000 | 1.09 ± 0.00 | 2.09 ± 0.00 | 6,835 ± 2 | 158,791 ± 51 |
| onchain-16384 | 3 | 1.000 ± 0.000 | 1.13 ± 0.00 | 2.12 ± 0.00 | 23,224 ± 0 | 460,743 ± 17 |
| onchain-65536 | 3 | 1.000 ± 0.000 | 1.29 ± 0.05 | 2.25 ± 0.01 | 88,762 ± 2 | 1,697,770 ± 78 |

### Fabric capacity (overloaded for 60 s, matched profile)

| operation | reps | sustained TPS | max txs / block | commit p50 (s) | rejected | invalid | monitor errors |
|---|---|---|---|---|---|---|---|
| appointment | 3 | 551.4 ± 59.5 | 783 ± 1 | 50.01 ± 2.72 | 41,317 ± 5,659 | 0 ± 0 | 0 ± 0 |
| offchain | 3 | 564.4 ± 18.0 | 759 ± 1 | 53.79 ± 0.95 | 39,078 ± 1,766 | 0 ± 0 | 0 ± 0 |
| onchain-1024 | 3 | 440.7 ± 9.3 | 537 ± 0 | 48.51 ± 8.86 | 32,808 ± 2,090 | 0 ± 0 | 0 ± 0 |
| onchain-4096 | 3 | 241.1 ± 25.0 | 280 ± 0 | 27.81 ± 3.24 | 29,662 ± 709 | 0 ± 0 | 0 ± 0 |
| onchain-16384 | 3 | 140.6 ± 7.7 | 96 ± 0 | 23.60 ± 2.10 | 5,298 ± 242 | 0 ± 0 | 0 ± 0 |
| onchain-65536 | 3 | 37.8 ± 5.7 | 26 ± 0 | 20.07 ± 8.23 | 525 ± 898 | 0 ± 0 | 0 ± 0 |

### Caliper 0.6.0 cross-check (AddRecordOffchain, fixed rate, 60 s, 8 workers)

| round | reps | succ | fail | send rate (TPS) | max latency (s) | min latency (s) | avg latency (s) | throughput (TPS) |
|---|---|---|---|---|---|---|---|---|
| offchain-200tps | 3 | 12,008.00 ± 0.00 | 0.00 ± 0.00 | 200.10 ± 0.00 | 2.68 ± 0.35 | 0.35 ± 0.02 | 1.45 ± 0.06 | 197.37 ± 0.12 |
| offchain-400tps | 3 | 24,008.00 ± 0.00 | 0.00 ± 0.00 | 400.03 ± 0.06 | 3.89 ± 1.13 | 0.77 ± 0.02 | 2.01 ± 0.17 | 393.57 ± 2.31 |
| offchain-50tps | 3 | 3,008.00 ± 0.00 | 0.00 ± 0.00 | 50.10 ± 0.00 | 2.19 ± 0.01 | 0.22 ± 0.00 | 1.21 ± 0.00 | 49.80 ± 0.00 |

# E2: block model

### E2: block model (OLS, 95 % CI)

| fit | slope | intercept | R² | blocks |
|---|---|---|---|---|
| Substrate block size vs our txs | 231.6 [231.6, 231.6] B/tx | 101 [76, 126] B | 0.99999 | 2,499 |
| Substrate normal-class weight vs our txs | 1,072.6 [1,072.6, 1,072.6] µs/tx | 0 [-0, 0] µs | 1.00000 | 2,499 |
| Fabric block size vs transactions | 5,537.4 [5,537.1, 5,537.8] B/tx | 756 [558, 954] B | 1.00000 | 2,388 |

Predicted weight-bound capacity: 1,399 txs/block [1,399, 1,399] = 233.1 TPS; largest observed block: 1,398 of our txs.

