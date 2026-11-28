#!/usr/bin/env bash
# E4a: availability under excess load on the local test network.
#
# Usage: overload.sh <single|all> <out-dir>
#
# Offers RATE tx/s (default 400, about 2x measured capacity) for DURATION s on a fresh
# 3-authority chain, either entirely through node 0's RPC endpoint (single) or spread over all
# nodes (all). The probe records every node's RPC round-trip time, best and finalized block
# throughout, so we can see whether the loaded node stays responsive, whether the other nodes
# are affected, and whether block production and finality continue.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
TARGET=${1:?single|all}; OUT=${2:?out}
N=3; RATE=${RATE:-400}; DURATION=${DURATION:-60}; QUIET=${QUIET:-20}
NET=$HOME/runs/e4-net
mkdir -p "$OUT"

PROBE=""
cleanup() {
	[[ -n "$PROBE" ]] && kill "$PROBE" 2> /dev/null
	for ((i = 0; i < N; i++)); do
		if [[ -f "$NET/node$i.log" ]]; then tail -300 "$NET/node$i.log" > "$OUT/node$i.log.tail"; fi
	done
	"$HERE/../network/stop.sh" "$NET"
}
trap cleanup EXIT

"$HERE/../network/launch.sh" "$N" "$NET" | tee "$OUT/network.txt"
event() { echo "$(date +%s%3N),$1" >> "$OUT/events.csv"; }
echo "epochMs,event" > "$OUT/events.csv"
echo "target=$TARGET N=$N rate=$RATE duration=$DURATION" > "$OUT/config.txt"

if [[ $TARGET == single ]]; then
	endpoints=ws://127.0.0.1:9944
else
	endpoints=$(for ((i = 0; i < N; i++)); do printf 'ws://127.0.0.1:%d\n' $((9944 + i)); done | paste -sd,)
fi

"$HERE/probe.sh" "$N" "$OUT/probe.csv" &
PROBE=$!
sleep "$QUIET"
event baseline_end

node "$HERE/../loadgen/loadgen.mjs" --endpoints "$endpoints" --rate "$RATE" --duration "$DURATION" \
	--workload record-offchain --out "$OUT" --label "overload target=$TARGET" > "$OUT/loadgen.log" 2>&1 &
LOAD=$!
until grep -q "submitting at" "$OUT/loadgen.log" 2> /dev/null; do
	kill -0 $LOAD 2> /dev/null || { echo "loadgen exited early" >&2; exit 1; }
	sleep 0.5
done
event load_start
until grep -q "submitted in" "$OUT/loadgen.log" 2> /dev/null; do sleep 0.5; done
event load_end
wait $LOAD
event drain_done
tail -3 "$OUT/loadgen.log"
