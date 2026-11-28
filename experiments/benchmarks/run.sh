#!/usr/bin/env bash
# E3: machine benchmark and pallet_healthcare weight benchmarks.
#
# Needs a node built with benchmarking enabled, kept separate from the node used for the network
# experiments (a runtime-benchmarks runtime cannot run a normal chain):
#   cargo build --release --features runtime-benchmarks
#   mkdir -p ~/artifacts/bench && cp target/release/solochain-template-node ~/artifacts/bench/
#
# Writes runtime/src/weights/pallet_healthcare.rs and keeps the raw outputs under ~/results.
set -euo pipefail
source ~/.cargo/env
cd "$(dirname "$0")/../.."
BENCH=${BENCH:-$HOME/artifacts/bench/solochain-template-node}
OUT=${OUT:-$HOME/results/e3-benchmarks/$(date +%Y%m%d-%H%M%S)}
mkdir -p "$OUT" runtime/src/weights

{
	echo "date: $(date -Is)"
	echo "commit: $(git rev-parse HEAD)"
	echo "rustc: $(rustc --version)"
	echo "node: $($BENCH --version)"
	lscpu | grep -E 'Model name|^CPU\(s\)|Thread|Core|Socket'
	free -g | head -2
	uname -a
} > "$OUT/environment.txt"

echo "== machine benchmark"
$BENCH benchmark machine --chain dev --allow-fail 2>&1 | tee "$OUT/machine.txt"

echo "== pallet benchmark"
$BENCH benchmark pallet \
	--chain dev \
	--wasm-execution compiled \
	--pallet pallet_healthcare \
	--extrinsic '*' \
	--steps 50 \
	--repeat 20 \
	--json-file "$OUT/pallet_healthcare.json" \
	--output runtime/src/weights/pallet_healthcare.rs \
	2>&1 | tee "$OUT/pallet.txt"

cp runtime/src/weights/pallet_healthcare.rs "$OUT/"
echo "results in $OUT"
