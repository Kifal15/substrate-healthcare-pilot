# Healthcare data management on Substrate: code and data

This repository contains the blockchain, the experiments and the results behind the paper
*Performance Evaluation of Substrate Blockchain Framework for Healthcare Data Management Applications:
A Pilot Study* (M. Z. Khan, M. Kaleem, S. Nazir).

It includes:

- **The blockchain**: a standalone Substrate chain built from the polkadot-sdk solochain template
  (release `stable2503`), with Aura block production and GRANDPA finality.
- **The healthcare pallet** (`pallets/healthcare/`): 21 functions for patient registration and roles,
  appointments, billing and insurance claims, medical assets, consent, and medical records stored
  on-chain or off-chain, with unit tests and runtime benchmarks.
- **Client-side encryption** (`experiments/crypto/`): AES-256-GCM for records, X25519 + HKDF-SHA256 +
  AES-256-GCM key wrapping, and BLAKE2-256 content hashes.
- **The experiments** (`experiments/`): an open-loop load generator, scripts for 3, 5 and 7-node networks,
  node failures, overload, network delay, storage and erasure, and a Hyperledger Fabric 2.5 baseline.
- **The results and analysis** (`experiments/results/`, `experiments/analysis/`): the aggregated results
  reported in the paper, the block-size model fit, and the code that produces the tables and figures.

All data are synthetic. No real patient data were used.

## Getting started

[RUNNING.md](RUNNING.md) explains how to build the chain, run the unit tests and benchmarks, start a
network, and repeat every experiment and the analysis.

Quick check (Ubuntu 24.04, Rust toolchain installed automatically from `rust-toolchain.toml`):

```sh
cargo test -p pallet-healthcare     # unit tests of the healthcare pallet
cargo build --release               # builds target/release/solochain-template-node
```

## Repository layout

| Path | Contents |
|---|---|
| `pallets/healthcare/` | The healthcare pallet, unit tests and benchmarks |
| `runtime/` | Runtime configuration: block limits, measured weights, genesis presets for 3, 5 and 7 authorities |
| `node/` | The node binary |
| `experiments/loadgen/` | Open-loop load generator and block monitor (Node.js) |
| `experiments/network/` | Scripts to start and stop local networks |
| `experiments/e1` to `e6`, `experiments/benchmarks/` | One folder per experiment |
| `experiments/fabric/` | Hyperledger Fabric baseline: chaincode, network and load generator |
| `experiments/crypto/` | Client-side envelope encryption |
| `experiments/analysis/` | Aggregation, model fit, tables and figures (Python) |
| `experiments/results/` | Results reported in the paper (per-transaction files are not included) |
| `docs/` | Notes, including the original solochain template README |

## Licence

Released under the Unlicense (see [LICENSE](LICENSE)), the same licence as the solochain template it is
built on.
