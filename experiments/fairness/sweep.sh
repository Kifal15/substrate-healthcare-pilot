#!/usr/bin/env bash
# Fairness experiments for the Substrate/Fabric comparison, run one after another so they never
# compete for the CPU.
#
#   s2       Substrate with 2 s blocks (block computation and size limits scaled by 1/3, so the
#            budget per second is unchanged): offered-rate sweep, 3 nodes, off-chain records
#   ffaults  Fabric node failures on the 4-orderer etcdraft network (cases o1 oleader o2 p1)
#   equiv    Substrate authorities that equivocate (1 of 5, 2 of 7)
#   fraft4   Fabric performance on the 4-orderer network at 50 and 200 tx/s
#
# Override with environment variables, e.g. PARTS="equiv" REPS=1 fairness_sweep.sh
set -uo pipefail
EXP=$HOME/healthchain/experiments
PARTS=${PARTS:-"s2 ffaults equiv fraft4"}
REPS=${REPS:-3}
S2_RATES=${S2_RATES:-"10 25 50 100 200 300 400"}
ROOT=${ROOT:-$HOME/results/fairness}
mkdir -p "$ROOT"
{
	echo "--- fairness pass"
	echo "commit: $(git -C "$EXP/.." rev-parse HEAD)"
	echo "parts: $PARTS  reps: $REPS  s2 rates: $S2_RATES"
	echo "node-2s sha256: $(sha256sum "$HOME/bin/node-2s" | cut -c1-16)"
	echo "started: $(date -Is)"
	chronyc tracking 2> /dev/null | grep -E 'System time|Frequency' | sed 's/^/  /'
} >> "$ROOT/sweep.txt"

for part in $PARTS; do
	case $part in
	s2)
		for r in $S2_RATES; do for k in $(seq 1 "$REPS"); do
			out="$ROOT/s2/rate$r/rep$k"; echo "=== s2 rate=$r rep=$k"
			mkdir -p "$(dirname "$out")"
			NODE=$HOME/bin/node-2s "$EXP/e1/run.sh" 3 "$r" 120 record-offchain "$out" > "$out.log" 2>&1 \
				|| echo "run failed: $out" | tee -a "$ROOT/failures.txt"
			tail -1 "$out.log"
		done; done ;;
	ffaults)
		for c in o1 oleader o2 p1; do for k in $(seq 1 "$REPS"); do
			out="$ROOT/ffaults/$c/rep$k"; echo "=== fabric faults case=$c rep=$k"
			mkdir -p "$(dirname "$out")"
			sg docker -c "$EXP/fabric/faults.sh $c $out" > "$out.log" 2>&1 \
				|| echo "run failed: $out" | tee -a "$ROOT/failures.txt"
			tail -1 "$out.log"
		done; done ;;
	equiv)
		for c in 5:1 7:2; do IFS=: read -r n f <<< "$c"; for k in $(seq 1 "$REPS"); do
			out="$ROOT/equiv/n$n-f$f/rep$k"; echo "=== equivocation N=$n f=$f rep=$k"
			mkdir -p "$(dirname "$out")"
			"$EXP/e8/equivocate.sh" "$n" "$f" "$out" > "$out.log" 2>&1 \
				|| echo "run failed: $out" | tee -a "$ROOT/failures.txt"
			tail -1 "$out.log"
		done; done ;;
	fraft4)
		for r in 50 200; do for k in $(seq 1 "$REPS"); do
			out="$ROOT/fraft4/rate$r/rep$k"; echo "=== fabric raft4 rate=$r rep=$k"
			mkdir -p "$(dirname "$out")"
			sg docker -c "$EXP/fabric/run.sh raft4 $r 120 record-offchain $out" > "$out.log" 2>&1 \
				|| echo "run failed: $out" | tee -a "$ROOT/failures.txt"
			tail -1 "$out.log"
		done; done ;;
	esac
done
echo "finished: $(date -Is)" >> "$ROOT/sweep.txt"
echo "ALL DONE $ROOT"
