# Running the healthcare chain and the experiments

This repository holds the system and every experiment behind the revised paper
"Performance Evaluation of Substrate Blockchain Framework for Healthcare Data Management
Applications - A Pilot Study". It is built on the polkadot-sdk solochain template (stable2503).
The template's own notes are in `docs/solochain-template-README.md`.

## 1. What is where

| Path | What it is |
|---|---|
| `pallets/healthcare/` | The healthcare pallet: 21 calls, 18 unit tests, 21 benchmarks |
| `runtime/` | The chain's runtime (limits, measured weights, genesis presets `local-3/5/7`) |
| `node/` | The node binary (`solochain-template-node`) |
| `experiments/loadgen/` | Open-loop load generator and block monitor (Node.js) |
| `experiments/network/` | Start and stop local 3/5/7-authority networks |
| `experiments/e1` … `e6/`, `benchmarks/` | One folder per experiment |
| `experiments/fabric/` | Hyperledger Fabric baseline: chaincode, network, load generator, Caliper |
| `experiments/resources/` | CPU and memory use of Substrate and Fabric under the same load |
| `experiments/fairness/` | Fairness checks: 2 s blocks, Fabric failures on four orderers, equivocating authorities |
| `experiments/crypto/` | Client-side envelope encryption (AES-256-GCM + ECIES) |
| `experiments/analysis/` | Aggregation, model fit, tables and figures (Python) |
| `experiments/results/` | The results reported in the paper (per-transaction `txs.csv` files are not included) |

## 2. Requirements

Tested on Ubuntu 24.04 (WSL2 on Windows 11), 20 vCPU, 23 GB RAM.

- Build tools: `sudo apt install build-essential clang curl git make libssl-dev protobuf-compiler pkg-config`
- Rust via rustup. The toolchain (1.86.0, with the wasm target) is pinned in
  `rust-toolchain.toml` and is installed automatically by the first `cargo` command.
- Node.js 18 or later, for the load generators: `sudo apt install nodejs npm`
- Python 3 with numpy, scipy and matplotlib, for the analysis:
  `sudo apt install python3-numpy python3-scipy python3-matplotlib`
- For timing experiments: chrony, to keep the clock accurate (see section 7).
- Only for E6: root access (network namespaces and `tc netem`).
- Only for the Fabric baseline: Docker Engine, Fabric 2.5 samples, images and binaries, and
  Caliper 0.6.0 (see section 6).

The scripts assume the repository is at `~/healthchain` and write results to `~/results`.
Put it there, or set `NODE=/path/to/solochain-template-node` and `ROOT=/path/to/results`.

## 3. Build and test

```bash
cd ~/healthchain
cargo build --release                    # node used for every experiment
cargo test -p pallet-healthcare          # 18 unit tests
cd experiments && npm install && cd ..   # load-generator dependencies
```

The first build takes a long time (about 30 to 60 minutes); later builds are incremental.

## 4. Try it by hand

Single-node development chain:

```bash
./target/release/solochain-template-node --dev
```

Then open https://polkadot.js.org/apps/#/explorer?rpc=ws://127.0.0.1:9944, go to
Developer > Extrinsics and call any `healthcare` function (for example
`healthcare.registerPatient`) from the Alice account.

A local network of 3, 5 or 7 authorities, as used in the experiments:

```bash
experiments/network/launch.sh 3 ~/runs/demo   # returns once all peers are connected and a block is final
experiments/network/stop.sh ~/runs/demo
```

Node i listens for RPC on port 9944+i.

## 5. Run the experiments

Run one experiment at a time on an otherwise idle machine. Every script prints where its
results go. Every sweep accepts environment variables to shrink it, which is the quickest way
to check that everything works:

```bash
# One E1 run: 3 authorities, 50 tx/s, 60 s, off-chain records
experiments/e1/run.sh 3 50 60 record-offchain ~/results/try/e1

# Full sweeps (defaults reproduce the paper)
experiments/e1/sweep.sh                                  # E1: 3/5/7 authorities x 10-400 tx/s x 5 reps x 120 s
AUTHORITIES="3" RATES="225 250 300" experiments/e1/sweep.sh   # E1 finer curve near capacity
experiments/e4/sweep.sh                                  # E4: sudo retest, authority faults, overload
experiments/e5/sweep.sh                                  # E5: crypto cost, erasure, fixed rate, capacity (incl. E1b)
sudo experiments/e6/sweep.sh                             # E6: emulated network delay (root)
```

Quick versions, for example: `AUTHORITIES="3" RATES="50" REPS=1 DURATION=30 experiments/e1/sweep.sh`,
`PARTS="sudo" experiments/e4/sweep.sh`, `PARTS="erasure crypto" experiments/e5/sweep.sh`,
`DELAYS="25" AUTHORITIES="3" REPS=1 sudo experiments/e6/sweep.sh`.

E3, runtime weights (needs a separate benchmark build, which cannot run a normal chain):

```bash
cargo build --release --features runtime-benchmarks
mkdir -p ~/artifacts/bench && cp target/release/solochain-template-node ~/artifacts/bench/
cargo build --release                    # rebuild the normal node afterwards
experiments/benchmarks/run.sh            # writes runtime/src/weights/pallet_healthcare.rs
```

## 6. Fabric baseline

Requirements: Docker Engine; fabric-samples (commit 5789681b) with Fabric 2.5.16 / CA 1.5.22
binaries and images in `~/fabric/fabric-samples`; Caliper 0.6.0 in `~/caliper`, bound with
`npx caliper bind --caliper-bind-sut fabric:2.4`.

```bash
sg docker -c "experiments/fabric/network.sh up matched"    # or: default
sg docker -c "experiments/fabric/network.sh down"
sg docker -c "experiments/fabric/sweep.sh"                  # rates, default, fixed, capacity, caliper
sg docker -c 'PARTS="rates" RATES="50" REPS=1 experiments/fabric/sweep.sh'   # quick check
```

The Fabric load generator runs 8 worker processes; a single process cannot sign fast enough
above about 200 tx/s.

### Resource use and fairness checks (Section 5.5.1, Section 5.8, Tables 18–20)

```bash
sg docker -c "experiments/resources/sweep.sh"        # CPU and memory, Substrate (3 nodes) and Fabric, 50 and 200 tx/s x 3 reps
python3 experiments/resources/aggregate.py ~/results/resources/<run-folder>

experiments/fairness/build_2s.sh                     # builds ~/bin/node-2s (2 s blocks, per-block limits / 3)
PARTS="s2"      experiments/fairness/sweep.sh        # Substrate with 2 s blocks, 10-400 tx/s
PARTS="ffaults" experiments/fairness/sweep.sh        # Fabric, 4 Raft orderers: follower, leader, 2 orderers or a peer down
PARTS="equiv"   experiments/fairness/sweep.sh        # 1 of 5 and 2 of 7 authorities equivocating, with a finalized-hash check
PARTS="fraft4"  experiments/fairness/sweep.sh        # Fabric on 4 orderers at 50 and 200 tx/s
python3 experiments/analysis/aggregate_fairness.py ~/results/fairness   # writes fairness.md
```

All four fairness parts run by default (`REPS=3`); results go to `~/results/fairness`. The Fabric
parts call Docker through `sg docker` themselves.

## 7. Clock accuracy (important for latency results)

Under WSL2 the Linux clock can drift by several percent, which corrupts latency measurements.
Install chrony and add `/etc/chrony/conf.d/benchmark.conf` containing:

```
maxslewrate 500
makestep 0.5 -1
```

then `sudo systemctl restart chrony`. Each run records its own drift in its summary; the worst
in the reported results is 0.001 %.

## 8. Analysis: tables and figures

Each aggregator takes the folder a sweep wrote. The last three read the combined layout of
`experiments/results/` (`e1-record-offchain/`, `e4-faults/`, `e5-storage/`, …), so copy new
runs into that layout before rerunning them.

```bash
cd ~/healthchain/experiments/analysis
python3 aggregate.py        ~/results/e1/<run-folder>       # E1 table
python3 aggregate_e4.py     ~/results/e4/<run-folder>
python3 aggregate_e5.py     ~/results/e5/<run-folder>
python3 aggregate_e6.py     ~/results/e6/<run-folder>
python3 aggregate_fabric.py ~/results/fabric/<run-folder>
python3 model_fit.py   ../results ../results/analysis       # E2 block model
python3 figures.py     ../results ../results/analysis/figures
python3 collect_tables.py ../results                        # writes results/analysis/tables.md
```

The figures and tables the paper uses are already in `experiments/results/analysis/`.
