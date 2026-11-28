#!/usr/bin/env bash
# One E6 run: N namespaced authorities with an emulated one-way p2p delay, under E1's load.
# Must run as root (network namespaces and tc); results are handed back to RUN_AS.
#
# Usage: run.sh <N> <delay-ms> <rate tx/s> <duration s> <out-dir>
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
N=${1:?N}; DELAY=${2:?delay}; RATE=${3:?rate}; DURATION=${4:?duration}; OUT=${5:?out}
RUN_AS=${RUN_AS:-${SUDO_USER:-$USER}}
NET=/home/$RUN_AS/runs/e6-net
mkdir -p "$OUT"
chown -R "$RUN_AS:$RUN_AS" "$OUT"

cleanup() {
	for ((i = 0; i < N; i++)); do
		if [[ -f "$NET/node$i.log" ]]; then tail -200 "$NET/node$i.log" > "$OUT/node$i.log.tail"; fi
	done
	"$HERE/../network/stop_ns.sh" "$NET"
	chown -R "$RUN_AS:$RUN_AS" "$OUT"
}
trap cleanup EXIT

"$HERE/../network/launch_ns.sh" "$N" "$DELAY" "$NET" | tee "$OUT/network.txt"
# Record the qdisc configuration actually applied, for the methods section.
for ((i = 0; i < N; i++)); do
	echo "--- hc$i"
	ip netns exec "hc$i" tc qdisc show dev eth0
	ip netns exec "hc$i" tc filter show dev eth0
done > "$OUT/tc.txt"
# Verify the emulated delay where it applies: a TCP handshake from node 0 to node 1's libp2p
# port crosses both delayed directions once, so it should take about 2 x delay.
for _ in 1 2 3 4 5; do
	ip netns exec hc0 curl -s -o /dev/null -m 5 -w '%{time_connect}\n' telnet://10.77.0.11:30333 < /dev/null || true
done > "$OUT/p2p-connect-s.txt"

endpoints=$(for ((i = 0; i < N; i++)); do printf 'ws://10.77.0.%d:9944\n' $((10 + i)); done | paste -sd,)
runuser -u "$RUN_AS" -- node "$HERE/../loadgen/loadgen.mjs" \
	--endpoints "$endpoints" \
	--rate "$RATE" \
	--duration "$DURATION" \
	--workload record-offchain \
	--out "$OUT" \
	--label "E6 N=$N delay=${DELAY}ms rate=$RATE" 2>&1 | tee "$OUT/loadgen.log"
