#!/usr/bin/env bash
# One E1 run on a fresh chain: launch N authorities, apply load, record results, tear down.
#
# Usage: run.sh <N> <rate tx/s> <duration s> <workload> <out-dir> [record size bytes]
#
# Every run starts from genesis so repetitions are independent.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
N=${1:?N}; RATE=${2:?rate}; DURATION=${3:?duration}; WORKLOAD=${4:?workload}; OUT=${5:?out}
SIZE=${6:-1024}
NET=$HOME/runs/e1-net

mkdir -p "$OUT"
SAMPLER=""
db_bytes() { du -sb "$NET"/node0/chains/*/db 2> /dev/null | awk '{s += $1} END {print s + 0}'; }
# On any exit, keep the tail of every node log (warnings, pool errors, finality stalls), stop
# the network, and record node 0's final database size (after RocksDB has flushed on shutdown).
cleanup() {
	[[ -n "$SAMPLER" ]] && kill "$SAMPLER" 2> /dev/null
	for ((i = 0; i < N; i++)); do
		if [[ -f "$NET/node$i.log" ]]; then tail -200 "$NET/node$i.log" > "$OUT/node$i.log.tail"; fi
	done
	"$HERE/../network/stop.sh" "$NET"
	echo "$(date +%s%3N),$(db_bytes),final" >> "$OUT/storage.csv"
}
trap cleanup EXIT
"$HERE/../network/launch.sh" "$N" "$NET" | tee "$OUT/network.txt"

# Node 0 database size every 5 s (epoch ms, bytes), for chain storage growth.
echo "epochMs,dbBytes,phase" > "$OUT/storage.csv"
(while true; do
	echo "$(date +%s%3N),$(db_bytes),run" >> "$OUT/storage.csv"
	sleep 5
done) &
SAMPLER=$!

endpoints=$(for ((i = 0; i < N; i++)); do printf 'ws://127.0.0.1:%d\n' $((9944 + i)); done | paste -sd,)

node "$HERE/../loadgen/loadgen.mjs" \
	--endpoints "$endpoints" \
	--rate "$RATE" \
	--duration "$DURATION" \
	--workload "$WORKLOAD" \
	--size "$SIZE" \
	--out "$OUT" \
	--label "N=$N rate=$RATE workload=$WORKLOAD size=$SIZE" 2>&1 | tee "$OUT/loadgen.log"
