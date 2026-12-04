# Performance Evaluation of Substrate for Healthcare Data Management: A Pilot Study

[![License: Unlicense](https://img.shields.io/badge/license-Unlicense-blue.svg)](LICENSE)
![Substrate](https://img.shields.io/badge/polkadot--sdk-stable2503-E6007A)
![Rust](https://img.shields.io/badge/rust-1.86.0-orange)
![Node.js](https://img.shields.io/badge/node.js-%E2%89%A518-339933)
![Hyperledger Fabric](https://img.shields.io/badge/baseline-Hyperledger%20Fabric%202.5.16-2F3134)

Code, experiments and results for the paper

> **Performance Evaluation of Substrate Blockchain Framework for Healthcare Data Management Applications: A Pilot Study**
> Muhammad Zalkifal Khan, Muhammad Kaleem, Sajid Nazir. *Manuscript under review.*

The repository contains a healthcare application built as a standalone Substrate blockchain, the scripts
that ran every experiment in the paper, the aggregated results, and the code that produces the paper's
tables and figures. Everything needed to repeat the study on a single Linux machine is included.

**All data are synthetic. No real patient data were used.**

---

## Contents

- [Overview](#overview)
- [Main results](#main-results)
- [Repository layout](#repository-layout)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Reproducing the experiments](#reproducing-the-experiments)
- [Regenerating the tables and figures](#regenerating-the-tables-and-figures)
- [Results data](#results-data)
- [Test environment](#test-environment)
- [Citation](#citation)
- [Licence](#licence)

---

## Overview

| Component | Description |
|---|---|
| Blockchain | Standalone Substrate chain (polkadot-sdk solochain template, release `stable2503`), not connected to Polkadot |
| Consensus | Aura block production (one block every 6 s) and GRANDPA finality (more than two-thirds of the authority nodes must vote); networks of 3, 5 and 7 authority nodes |
| Healthcare pallet | 21 functions: patient registration and roles, appointments, billing and insurance claims, medical assets, consent, and medical records stored on-chain or off-chain |
| Access control | Roles (patient, doctor, insurer, hospital administrator) assigned by an administrator; a doctor can add a record only with the patient's consent; only the patient can share or erase a record |
| Encryption | On the user's device: AES-256-GCM for each record, X25519 + HKDF-SHA256 + AES-256-GCM to wrap the record key for each doctor, BLAKE2-256 hash of the encrypted record stored on-chain |
| Load generator | Open-loop Node.js client: transactions are signed in advance and sent at a fixed rate to all nodes |
| Baseline | The same healthcare functions as a Hyperledger Fabric 2.5.16 chaincode, tested on the same machine |

## Main results

Measured on one machine (see [Test environment](#test-environment)); full details are in the paper.

| Aspect | Result |
|---|---|
| Throughput | Every transaction finalised up to 225 tx/s; capacity of about 233 off-chain record transactions per second |
| Latency below capacity | Median inclusion time 3.1 to 3.9 s; median finality time 16.4 to 17.5 s |
| Block size | 101 bytes per block plus 231.6 bytes per transaction (R² = 0.99999, 2,499 blocks) |
| Storage | A 64 KiB record stored on-chain grows each node's database 32 times more than an off-chain record, and capacity falls to 9.8 records per second |
| Erasure | An erased on-chain record stays readable in the old blocks; an off-chain record can be deleted |
| Encryption cost | Every encryption step took less than 1 ms on one CPU thread |
| Node failures | Finality stops only when one-third or more of the authority nodes fail; no transaction was lost, and finality resumed 5.0 to 5.6 s after recovery |
| Overload | At about twice the capacity, every node still answered 95% of requests within 1.5 ms |
| Network delay | 100 ms added in each direction increased the median finality time by less than 0.8 s |
| Misbehaving authorities | With 1 of 5 or 2 of 7 authorities equivocating (a second node signing with the same keys), finality never fell more than 3 blocks behind, every honest node finalised the same blocks, and every transaction completed |
| Fabric baseline | Fabric handled about 564 off-chain records per second with a median commit time of 1.1 to 1.3 s; Substrate used about 24 times less block space per transaction |
| Fairer comparison: 2 s blocks | With 2 s blocks and the same capacity per second, Substrate's median finality time fell to 6.4 to 6.8 s (inclusion 1.0 to 1.5 s) up to 225 tx/s, and capacity stayed at 233 tx/s |
| Fairer comparison: Fabric failures | On four Raft orderers, losing one orderer (follower or leader) was tolerated; losing 2 of 4 orderers or one of the two endorsing peers stopped commits, and only 60.5% and 65.6% of transactions completed |
| Resource use | At 50 / 200 tx/s the whole network used 45 / 96% of one CPU core for Substrate (3 nodes) and 85 / 301% for Fabric; memory 589 / 675 MiB and 380 / 754 MiB |

## Repository layout

```
.
├── pallets/healthcare/        Healthcare pallet: 21 functions, unit tests, benchmarks
├── runtime/                   Runtime: block limits, measured weights, genesis presets (local-3/5/7)
├── node/                      Node binary (solochain-template-node)
├── experiments/
│   ├── loadgen/               Open-loop load generator and block monitor (Node.js)
│   ├── network/               Start/stop local 3-, 5- and 7-node networks
│   ├── e1/                    Throughput and latency sweep
│   ├── e4/                    Node failures, overload, administrator (sudo) key
│   ├── e5/                    Storage modes, erasure, encryption cost, capacity
│   ├── e6/                    Added network delay (network namespaces + tc netem)
│   ├── benchmarks/            Runtime benchmarks of the healthcare functions
│   ├── fabric/                Hyperledger Fabric baseline: chaincode, network, load generator, Caliper
│   ├── resources/             CPU and memory use of Substrate and Fabric under the same load
│   ├── fairness/              2 s blocks, Fabric failures on four orderers, equivocating authorities
│   ├── crypto/                Client-side envelope encryption
│   ├── analysis/              Aggregation, model fit, tables and figures (Python)
│   └── results/               Results reported in the paper
├── RUNNING.md                 Detailed guide to building, running and reproducing everything
└── docs/                      Rust setup notes and the original template README
```

## Requirements

Tested on Ubuntu 24.04 (WSL2 on Windows 11).

| For | You need |
|---|---|
| Building the chain | `build-essential clang curl git make libssl-dev protobuf-compiler pkg-config`, and Rust via [rustup](https://rustup.rs) (the 1.86.0 toolchain is installed automatically from `rust-toolchain.toml`) |
| Experiments | Node.js 18 or later, and chrony for an accurate clock |
| Analysis | Python 3 with numpy, scipy and matplotlib |
| Network-delay experiment (E6) | Root access, for network namespaces and `tc netem` |
| Fabric baseline | Docker Engine, fabric-samples with Fabric 2.5.16 and CA 1.5.22, and Hyperledger Caliper 0.6.0 |

```bash
sudo apt install build-essential clang curl git make libssl-dev protobuf-compiler pkg-config \
                 nodejs npm chrony python3-numpy python3-scipy python3-matplotlib
curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh
```

## Quick start

The scripts expect the repository at `~/healthchain` and write results to `~/results`
(set `NODE=` and `ROOT=` to use other locations).

```bash
git clone https://github.com/Kifal15/substrate-healthcare-pilot.git ~/healthchain
cd ~/healthchain

cargo test -p pallet-healthcare          # unit tests of the healthcare pallet
cargo build --release                    # node used by every experiment (first build: 30 to 60 min)
(cd experiments && npm install)          # load-generator dependencies
```

Try the chain by hand:

```bash
./target/release/solochain-template-node --dev
```

Open <https://polkadot.js.org/apps/#/explorer?rpc=ws://127.0.0.1:9944>, go to
**Developer → Extrinsics** and call any `healthcare` function (for example `registerPatient`) from Alice.

Start and stop a 3-node network like the one used in the experiments:

```bash
experiments/network/launch.sh 3 ~/runs/demo    # returns when all nodes are connected and a block is final
experiments/network/stop.sh ~/runs/demo
```

A single short experiment run, to check that everything works (3 nodes, 50 tx/s, 60 s):

```bash
experiments/e1/run.sh 3 50 60 record-offchain ~/results/try/e1
```

## Reproducing the experiments

Run one experiment at a time on an otherwise idle machine, with chrony keeping the clock accurate
(see [RUNNING.md, section 7](RUNNING.md#7-clock-accuracy-important-for-latency-results)).
Each sweep prints where it writes its results. Section, table and figure numbers refer to the revised manuscript.

| Experiment | Command | Default design | Paper |
|---|---|---|---|
| E1: throughput and latency | `experiments/e1/sweep.sh` | 3, 5 and 7 nodes × 10–400 tx/s × 5 repetitions × 120 s | Section 5.2, Tables 6–7, Figs. 4–5 |
| E1, near capacity | `AUTHORITIES="3" RATES="225 250 300" experiments/e1/sweep.sh` | Finer rates around the capacity limit | Section 5.2 |
| Block-size model | `python3 experiments/analysis/model_fit.py experiments/results experiments/results/analysis` | Fit over all measured blocks | Section 5.3, Eqs. (1)–(2), Fig. 6 |
| E5: capacity per transaction type | `PARTS="capacity" experiments/e5/sweep.sh` | 5 record types × 3 repetitions, overload for 60 s | Section 5.3, Table 8, Fig. 7 |
| E5: storage cost | `PARTS="fixed" experiments/e5/sweep.sh` | Off-chain and 1–64 KiB on-chain records, 5 tx/s, 5 repetitions × 120 s | Section 5.4.1, Table 9, Fig. 8 |
| E5: erasure | `PARTS="erasure" experiments/e5/sweep.sh` | 4 KB record in each mode, shared with a doctor, then erased | Section 5.4.2, Table 10 |
| E5: encryption cost | `PARTS="crypto" experiments/e5/sweep.sh` | Each step timed 2,000 times for 1–64 KiB records | Section 5.4.3, Table 11 |
| E4: node failures | `PARTS="faults" experiments/e4/sweep.sh` | 5 failure cases (3:1, 5:1, 5:2, 7:2, 7:3) × 3 repetitions, 60 s outage at 10 tx/s | Section 5.5.1, Table 12, Fig. 9 |
| E4: overload | `PARTS="overload" experiments/e4/sweep.sh` | 400 tx/s for 60 s, to one node and to all nodes, 3 repetitions | Section 5.5.2, Table 13 |
| E4: administrator key | `PARTS="sudo" experiments/e4/sweep.sh` | State deletion with the sudo key; finalised history checked | Section 5.5.3 |
| E6: network delay | `sudo experiments/e6/sweep.sh` | 3, 5 and 7 nodes × 0, 25 and 100 ms one-way delay × 3 repetitions, 50 tx/s for 120 s | Section 5.6, Table 14, Fig. 10 |
| E3: function cost | `experiments/benchmarks/run.sh` (needs a benchmark build, see below) | All 21 healthcare functions, Substrate benchmarking tool | Section 5.7, Table 15 |
| Fabric baseline | `sg docker -c "experiments/fabric/sweep.sh"` | 10–1,000 tx/s × 3 repetitions, block-setting variants, capacity, Caliper check | Section 5.8, Tables 16–18 |
| Resource use | `sg docker -c "experiments/resources/sweep.sh"` | CPU and memory of Substrate (3 nodes) and Fabric at 50 and 200 tx/s × 3 repetitions | Section 5.8, Table 18 |
| Fairness: 2 s blocks | `experiments/fairness/build_2s.sh`, then `PARTS=s2 experiments/fairness/sweep.sh` | Substrate with 2 s blocks and the per-block limits divided by 3, 10–400 tx/s × 3 | Section 5.8, Table 19 |
| Fairness: Fabric failures | `PARTS=ffaults experiments/fairness/sweep.sh` | Fabric on four Raft orderers: follower, leader, 2 of 4 orderers or one peer stopped for 60 s, × 3 | Section 5.8, Table 20 |
| Equivocating authorities | `PARTS=equiv experiments/fairness/sweep.sh` | A second node with the same authority keys (1 of 5, 2 of 7) for 60 s, × 3, with a finalized-hash safety check | Section 5.5.1 |

Running `experiments/e4/sweep.sh` or `experiments/e5/sweep.sh` without `PARTS` runs all of its parts.
Every sweep accepts environment variables to make it smaller, which is the quickest way to test the setup:

```bash
AUTHORITIES="3" RATES="50" REPS=1 DURATION=30 experiments/e1/sweep.sh
PARTS="sudo" experiments/e4/sweep.sh
PARTS="erasure crypto" experiments/e5/sweep.sh
DELAYS="25" AUTHORITIES="3" REPS=1 sudo experiments/e6/sweep.sh
sg docker -c 'PARTS="rates" RATES="50" REPS=1 experiments/fabric/sweep.sh'
```

**Runtime benchmarks (E3)** need a separate build of the node:

```bash
cargo build --release --features runtime-benchmarks
mkdir -p ~/artifacts/bench && cp target/release/solochain-template-node ~/artifacts/bench/
cargo build --release                    # rebuild the normal node afterwards
experiments/benchmarks/run.sh            # writes runtime/src/weights/pallet_healthcare.rs
```

**Fabric baseline** setup (fabric-samples, images, binaries and Caliper) is described in
[RUNNING.md, section 6](RUNNING.md#6-fabric-baseline).

## Regenerating the tables and figures

The paper's tables and figures can be rebuilt from the results in this repository without
rerunning any experiment:

```bash
cd experiments/analysis
python3 model_fit.py      ../results ../results/analysis           # block-size and capacity model
python3 figures.py        ../results ../results/analysis/figures   # all figures (PNG and PDF)
python3 collect_tables.py ../results                               # all tables -> results/analysis/tables.md
```

To aggregate a new run, pass the folder its sweep wrote, for example
`python3 aggregate.py ~/results/e1/<run-folder>` (or `aggregate_e4.py`, `aggregate_e5.py`,
`aggregate_e6.py`, `aggregate_fabric.py`).

| Figure file (`experiments/results/analysis/figures/`) | Paper |
|---|---|
| `fig1_throughput` | Fig. 4: transactions processed against transactions sent |
| `fig2_latency` | Fig. 5: inclusion and finality time against sending rate |
| `fig7_block_model` | Fig. 6: block size against transactions per block |
| `fig3_capacity` | Fig. 7: maximum rate for each transaction type |
| `fig4_storage` | Fig. 8: storage cost per record for each storage mode |
| `fig5_faults` | Fig. 9: newest and finalised block during node failures |
| `fig6_delay` | Fig. 10: inclusion and finality time with added network delay |

## Results data

`experiments/results/` holds the results reported in the paper:

| Folder | Contents |
|---|---|
| `e1-record-offchain/` | Throughput and latency runs for 3, 5 and 7 nodes (`aggregate.md`, per-run summaries and block logs) |
| `e3-benchmarks/` | Raw output of the Substrate benchmarking tool |
| `e4-faults/` | Node failures, overload and sudo-key runs |
| `e5-storage/` | Storage cost, capacity, erasure and encryption-cost runs |
| `e6-network-delay/` | Runs with 0, 25 and 100 ms of added delay |
| `fabric-baseline/` | Fabric runs, including the Caliper check |
| `resources/` | Resource-use samples per run and `summary.txt` (from `experiments/resources/aggregate.py`) |
| `fairness/` | 2 s blocks, Fabric failures, equivocation and four-orderer runs; `fairness.md` has the tables (from `experiments/analysis/aggregate_fairness.py`) |
| `analysis/` | Block-model fit, all tables (`tables.md`) and all figures |

Each sweep folder contains a `sweep.txt` with the git commit, settings and clock status of that sweep,
and each run records its own clock drift (the largest in the reported results is 0.001%).
Per-transaction log files (`txs.csv`) are not included because of their size.

## Test environment

| Item | Setting |
|---|---|
| CPU | Intel Xeon E5-2630 v4, 10 cores / 20 threads, 2.2 GHz |
| Memory | 23 GB |
| Operating system | Ubuntu 24.04 under WSL2 on Windows 11 |
| Toolchain | Rust 1.86.0, Node.js 18+, Python 3 |
| Blockchain | polkadot-sdk solochain template, release `stable2503` |
| Baseline | Hyperledger Fabric 2.5.16, Fabric CA 1.5.22, Caliper 0.6.0 |

All nodes of a network ran on this one machine.

## Citation

If you use this code or data, please cite the paper (citation details will be updated on publication):

```bibtex
@unpublished{khan_substrate_healthcare_pilot,
  author = {Khan, Muhammad Zalkifal and Kaleem, Muhammad and Nazir, Sajid},
  title  = {Performance Evaluation of Substrate Blockchain Framework for Healthcare Data Management Applications: A Pilot Study},
  note   = {Manuscript under review. Code and data: https://github.com/Kifal15/substrate-healthcare-pilot},
  year   = {2026}
}
```

GitHub also reads [CITATION.cff](CITATION.cff) to show a "Cite this repository" button.

## Licence

Released under the [Unlicense](LICENSE), the same licence as the polkadot-sdk solochain template this
project is built on.
