#!/usr/bin/env bash
# E4b: authority faults. One run on a fresh N-authority chain under a steady load.
#
# Usage: faults.sh <N> <f> <out-dir>
#
# Timeline (seconds from load start): 0 load starts at RATE tx/s for DURATION s; FAULT_AT stop
# the f highest-numbered authorities; RECOVER_AT restart them. Node 0 is never stopped, so it
# carries the load and is the monitor's view of the chain.
#
# GRANDPA finalizes only with votes from more than 2/3 of authorities, so finality should stall
# once f >= N/3, while Aura keeps producing blocks in the slots of the authorities still online.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
N=${1:?N}; F=${2:?f}; OUT=${3:?out}
RATE=${RATE:-10}; DURATION=${DURATION:-180}; FAULT_AT=${FAULT_AT:-60}; RECOVER_AT=${RECOVER_AT:-120}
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
echo "N=$N f=$F rate=$RATE duration=$DURATION fault_at=$FAULT_AT recover_at=$RECOVER_AT" > "$OUT/config.txt"

"$HERE/probe.sh" "$N" "$OUT/probe.csv" &
PROBE=$!

node "$HERE/../loadgen/loadgen.mjs" --endpoints ws://127.0.0.1:9944 --rate "$RATE" \
	--duration "$DURATION" --workload record-offchain --drain 180 --out "$OUT" \
	--label "faults N=$N f=$F" > "$OUT/loadgen.log" 2>&1 &
LOAD=$!

# Wait for the load generator to start submitting, then follow the fault timeline from there.
until grep -q "submitting at" "$OUT/loadgen.log" 2> /dev/null; do
	kill -0 $LOAD 2> /dev/null || { echo "loadgen exited early" >&2; exit 1; }
	sleep 0.5
done
event load_start
sleep "$FAULT_AT"
for ((i = N - 1; i >= N - F; i--)); do "$HERE/../network/node.sh" stop "$NET" "$i"; done
event "fault_stop_f$F"
sleep $((RECOVER_AT - FAULT_AT))
for ((i = N - 1; i >= N - F; i--)); do "$HERE/../network/node.sh" start "$NET" "$i"; done
event "fault_restart_f$F"

wait $LOAD
event load_done
tail -3 "$OUT/loadgen.log"
