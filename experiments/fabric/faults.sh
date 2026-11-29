#!/usr/bin/env bash
# Fabric counterpart of e4/faults.sh: node failures on the 4-orderer etcdraft network.
#
# Usage: faults.sh <case> <out-dir>
#
# Cases (Raft needs a majority of the 4 orderers, i.e. 3, to order blocks):
#   o1       stop one follower orderer (within Raft's limit)
#   oleader  stop the current Raft leader (within the limit, but forces a leader election)
#   o2       stop two orderers, including the leader (beyond the limit)
#   p1       stop peer0.org2 (the endorsement policy needs both organizations)
#
# Timeline (seconds from load start), as in the Substrate runs: 0 load starts at RATE tx/s for
# DURATION s; FAULT_AT stop the nodes; RECOVER_AT restart them. The client always talks to
# peer0.org1's gateway, which is never stopped.
# Needs the docker group (run under `sg docker -c ...` if the login predates it).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
CASE=${1:?case: o1|oleader|o2|p1}; OUT=${2:?out}
RATE=${RATE:-10}; DURATION=${DURATION:-180}; FAULT_AT=${FAULT_AT:-60}; RECOVER_AT=${RECOVER_AT:-120}
mkdir -p "$OUT"

ORDERERS=(orderer.example.com orderer2.example.com orderer3.example.com orderer4.example.com)
OPS=(9443 9446 9447 9448)

cleanup() {
	for c in peer0.org1.example.com peer0.org2.example.com "${ORDERERS[@]}"; do
		docker logs --tail 300 "$c" > "$OUT/$c.log.tail" 2>&1 || true
	done
	"$HERE/network.sh" down
}
trap cleanup EXIT

leader() { # index of the orderer that reports itself as Raft leader (-1 if none answers)
	# Read each metrics page into a variable first: piping curl into `grep -q` makes curl fail
	# with SIGPIPE, which pipefail would turn into a false result.
	local i m
	for i in 0 1 2 3; do
		m=$(curl -s -m 2 "http://127.0.0.1:${OPS[$i]}/metrics" || true)
		if grep -q '^consensus_etcdraft_is_leader{channel="healthchannel"} 1' <<< "$m"; then
			echo "$i"; return
		fi
	done
	echo -1
}

"$HERE/network.sh" up raft4 | tee "$OUT/network.txt"
docker ps --format '{{.Image}} {{.Names}}' > "$OUT/containers.txt"
event() { echo "$(date +%s%3N),$1" >> "$OUT/events.csv"; }
echo "epochMs,event" > "$OUT/events.csv"
echo "case=$CASE rate=$RATE duration=$DURATION fault_at=$FAULT_AT recover_at=$RECOVER_AT" > "$OUT/config.txt"

node "$HERE/loadgen-fabric.mjs" --rate "$RATE" --duration "$DURATION" --workload record-offchain \
	--drain "${DRAIN:-180}" --out "$OUT" --label "fabric faults case=$CASE" > "$OUT/loadgen.log" 2>&1 &
LOAD=$!
until grep -q "submitting at" "$OUT/loadgen.log" 2> /dev/null; do
	kill -0 $LOAD 2> /dev/null || { echo "loadgen exited early" >&2; exit 1; }
	sleep 0.5
done
event load_start
sleep "$FAULT_AT"

L=-1
for _ in 1 2 3 4 5; do L=$(leader); [[ $L -ge 0 ]] && break; sleep 1; done
if [[ $CASE != p1 && $L -lt 0 ]]; then echo "could not find the Raft leader" >&2; exit 1; fi
echo "raft leader before fault: $([[ $L -ge 0 ]] && echo "${ORDERERS[$L]}" || echo unknown)" | tee -a "$OUT/config.txt"
case $CASE in
o1) # a follower: the highest-numbered orderer that is not the leader
	for i in 3 2 1 0; do [[ $i != "$L" ]] && { TARGETS=("${ORDERERS[$i]}"); break; }; done ;;
oleader) TARGETS=("${ORDERERS[$L]}") ;;
o2) # the leader and one follower
	for i in 3 2 1 0; do [[ $i != "$L" ]] && { F=$i; break; }; done
	TARGETS=("${ORDERERS[$L]}" "${ORDERERS[$F]}") ;;
p1) TARGETS=(peer0.org2.example.com) ;;
*) echo "unknown case $CASE" >&2; exit 1 ;;
esac
if [[ $CASE == o2 && "${TARGETS[0]}" == "${TARGETS[1]}" ]]; then echo "o2 needs two different orderers" >&2; exit 1; fi
echo "stopped: ${TARGETS[*]}" | tee -a "$OUT/config.txt"
docker stop -t 1 "${TARGETS[@]}" > /dev/null
event "fault_stop_$CASE"
sleep $((RECOVER_AT - FAULT_AT))
docker start "${TARGETS[@]}" > /dev/null
event "fault_restart_$CASE"
sleep 5
L2=$(leader)
echo "raft leader after restart: $([[ $L2 -ge 0 ]] && echo "${ORDERERS[$L2]}" || echo unknown)" | tee -a "$OUT/config.txt"

wait $LOAD
event load_done
tail -3 "$OUT/loadgen.log"
