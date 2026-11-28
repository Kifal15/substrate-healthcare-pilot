## E5a: fixed rate (5 tx/s, 120 s)

| mode | reps | success | throughput TPS | inclusion p50 (s) | finality p50 (s) | finality p95 (s) | extrinsic (B) | block size (B) | DB growth / record (B) |
|---|---|---|---|---|---|---|---|---|---|
| offchain | 5 | 1.000 ± 0.000 | 5.00 ± 0.00 | 2.96 ± 0.07 | 16.31 ± 0.07 | 19.07 ± 0.06 | 231 ± 0 | 6,795 ± 0 | 8,892 ± 14 |
| onchain-1024 | 5 | 1.000 ± 0.000 | 5.00 ± 0.00 | 2.96 ± 0.05 | 16.39 ± 0.12 | 19.15 ± 0.12 | 1,197 ± 0 | 34,395 ± 0 | 12,849 ± 74 |
| onchain-4096 | 5 | 1.000 ± 0.000 | 5.00 ± 0.00 | 2.94 ± 0.03 | 16.36 ± 0.06 | 19.11 ± 0.05 | 4,269 ± 0 | 124,606 ± 3,340 | 22,486 ± 68 |
| onchain-16384 | 5 | 1.000 ± 0.000 | 5.00 ± 0.00 | 3.01 ± 0.07 | 16.41 ± 0.11 | 19.19 ± 0.12 | 16,561 ± 0 | 473,366 ± 0 | 77,473 ± 72 |
| onchain-65536 | 5 | 1.000 ± 0.000 | 5.00 ± 0.00 | 3.14 ± 0.03 | 16.51 ± 0.05 | 19.27 ± 0.05 | 65,713 ± 0 | 1,877,709 ± 0 | 286,810 ± 1,450 |

## E5b / E1b: capacity per operation (overloaded for 60 s)

| operation | reps | extrinsics / block (max) | capacity TPS | extrinsic (B) |
|---|---|---|---|---|
| transfer | 3 | 1,974 ± 0 | 329.0 ± 0.0 | 142 ± 0 |
| appointment | 3 | 1,640 ± 0 | 273.3 ± 0.0 | 179 ± 0 |
| offchain | 3 | 1,398 ± 0 | 233.0 ± 0.0 | 231 ± 0 |
| onchain-1024 | 3 | 1,422 ± 0 | 237.0 ± 0.0 | 1,197 ± 0 |
| onchain-4096 | 3 | 921 ± 0 | 153.5 ± 0.0 | 4,269 ± 0 |
| onchain-16384 | 3 | 237 ± 0 | 39.5 ± 0.0 | 16,561 ± 0 |
| onchain-65536 | 3 | 59 ± 0 | 9.8 ± 0.0 | 65,713 ± 0 |

## E5c: erasure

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

## Client-side envelope encryption cost (Node v18.19.1, median of 2000, single thread)

| ciphertext (B) | encrypt + hash (µs) | wrap key (µs) | unwrap key (µs) | verify + decrypt (µs) |
|---|---|---|---|---|
| 1,024 | 53.5 | 731.0 | 350.9 | 28.9 |
| 4,096 | 66.6 | 670.7 | 337.6 | 35.4 |
| 16,384 | 97.3 | 701.0 | 332.2 | 82.8 |
| 65,536 | 349.2 | 714.3 | 336.7 | 315.8 |

