#!/usr/bin/env bash
# E8: misbehaving (equivocating) authorities. One run on a fresh N-authority chain under load.
#
# Usage: equivocate.sh <N> <f> <out-dir>
#
# For each of the f highest-numbered authorities a second node is started with the same
# authority keys (dev key flag), its own database and ports. Both copies then produce blocks in
# that authority's Aura slots (two different blocks for one slot) and cast GRANDPA votes with the
# same key, i.e. the authority equivocates. GRANDPA is safe while fewer than one-third of the
# authorities are faulty, so with f < N/3 finality should continue and all honest nodes should
# finalize the same blocks.
#
# Timeline (seconds from load start): 0 load starts at RATE tx/s (to node 0) for DURATION s;
# EQUIV_AT start the duplicates; EQUIV_END stop them. After the load, the finalized block hash
# at every height is compared across all honest nodes.
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
N=${1:?N}; F=${2:?f}; OUT=${3:?out}
RATE=${RATE:-10}; DURATION=${DURATION:-180}; EQUIV_AT=${EQUIV_AT:-60}; EQUIV_END=${EQUIV_END:-120}
NODE=${NODE:-$HOME/healthchain/target/release/solochain-template-node}
NET=$HOME/runs/e8-net
KEYS=(alice bob charlie dave eve ferdie one)
mkdir -p "$OUT"

PROBE=""; DUPS=()
cleanup() {
	[[ -n "$PROBE" ]] && kill "$PROBE" 2> /dev/null
	for p in "${DUPS[@]}"; do kill "$p" 2> /dev/null || true; done
	for ((i = 0; i < N; i++)); do
		if [[ -f "$NET/node$i.log" ]]; then cp "$NET/node$i.log" "$OUT/node$i.log"; fi
	done
	for f in "$NET"/dup*.log; do [[ -f "$f" ]] && cp "$f" "$OUT/"; done
	"$HERE/../network/stop.sh" "$NET"
}
trap cleanup EXIT

"$HERE/../network/launch.sh" "$N" "$NET" | tee "$OUT/network.txt"
event() { echo "$(date +%s%3N),$1" >> "$OUT/events.csv"; }
echo "epochMs,event" > "$OUT/events.csv"
echo "N=$N f=$F rate=$RATE duration=$DURATION equiv_at=$EQUIV_AT equiv_end=$EQUIV_END" > "$OUT/config.txt"

"$HERE/../e4/probe.sh" "$N" "$OUT/probe.csv" &
PROBE=$!

node "$HERE/../loadgen/loadgen.mjs" --endpoints ws://127.0.0.1:9944 --rate "$RATE" \
	--duration "$DURATION" --workload record-offchain --drain 180 --out "$OUT" \
	--label "equivocation N=$N f=$F" > "$OUT/loadgen.log" 2>&1 &
LOAD=$!
until grep -q "submitting at" "$OUT/loadgen.log" 2> /dev/null; do
	kill -0 $LOAD 2> /dev/null || { echo "loadgen exited early" >&2; exit 1; }
	sleep 0.5
done
event load_start
sleep "$EQUIV_AT"

PEER0=$("$NODE" key inspect-node-key --file "$NET/node0.key")
for ((k = 0; k < F; k++)); do
	i=$((N - 1 - k))
	"$NODE" --chain "local-$N" --base-path "$NET/dup$i" "--${KEYS[$i]}" --name "dup$i" \
		--port $((30350 + i)) --rpc-port $((9960 + i)) --prometheus-port $((9640 + i)) \
		--bootnodes "/ip4/127.0.0.1/tcp/30333/p2p/$PEER0" --unsafe-force-node-key-generation \
		--allow-private-ip --discover-local --no-telemetry > "$NET/dup$i.log" 2>&1 &
	DUPS+=($!)
	echo "duplicate of node$i (${KEYS[$i]}) started" | tee -a "$OUT/config.txt"
done
event equiv_start
sleep $((EQUIV_END - EQUIV_AT))
for p in "${DUPS[@]}"; do kill "$p" 2> /dev/null || true; done
DUPS=()
event equiv_stop

wait $LOAD
event load_done
tail -3 "$OUT/loadgen.log"

# Safety check: the finalized block hash at every height must be the same on all honest nodes.
rpc() { curl -s -m 5 -H 'Content-Type: application/json' -d "{\"id\":1,\"jsonrpc\":\"2.0\",\"method\":\"$2\",\"params\":$3}" "http://127.0.0.1:$((9944 + $1))"; }
minfin=""
for ((i = 0; i < N; i++)); do
	fh=$(rpc "$i" chain_getFinalizedHead '[]' | jq -r .result)
	n=$(($(rpc "$i" chain_getHeader "[\"$fh\"]" | jq -r .result.number)))
	echo "node$i finalized #$n" >> "$OUT/safety.txt"
	[[ -z "$minfin" || $n -lt $minfin ]] && minfin=$n
done
mismatch=0
for ((h = 1; h <= minfin; h++)); do
	ref=$(rpc 0 chain_getBlockHash "[$h]" | jq -r .result)
	for ((i = 1; i < N; i++)); do
		[[ "$(rpc "$i" chain_getBlockHash "[$h]" | jq -r .result)" == "$ref" ]] || mismatch=$((mismatch + 1))
	done
done
echo "heights_checked=$minfin mismatches=$mismatch" | tee -a "$OUT/safety.txt"
