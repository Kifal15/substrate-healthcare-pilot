#!/usr/bin/env bash
# E5: on-chain vs off-chain medical records, on a fresh 3-authority chain per run.
#
#   fixed     every storage mode at the same low rate (5 tx/s, below every mode's capacity):
#             latency, block size and chain storage growth per record
#   capacity  each mode offered well above its expected capacity for 60 s: maximum records
#             per block (weight-bound for small records, block-length-bound for large ones)
#   erasure   E5c: what erase_record removes from state vs what block history keeps
#   crypto    client-side envelope encryption cost per record size
#
# Override with environment variables, e.g. PARTS="fixed" REPS_FIXED=3 sweep.sh
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
E1="$HERE/../e1"
PARTS=${PARTS:-"crypto erasure fixed capacity"}
REPS_FIXED=${REPS_FIXED:-5}
REPS_CAP=${REPS_CAP:-3}
N=3
ROOT=${ROOT:-$HOME/results/e5/$(date +%Y%m%d-%H%M%S)}
# mode:size:capacity-rate. Capacity rates are about 2x the expected limit (block weight for
# off-chain and 1 KiB, block length = 3.75 MiB normal-class for 4-64 KiB).
MODES=${MODES:-"offchain:0:400 onchain:1024:400 onchain:4096:300 onchain:16384:80 onchain:65536:20"}

mkdir -p "$ROOT"
{
	echo "--- e5 pass"
	echo "commit: $(git -C "$HERE/../.." rev-parse HEAD)"
	echo "parts: $PARTS  reps fixed/capacity: $REPS_FIXED/$REPS_CAP  authorities: $N"
	echo "modes: $MODES"
	echo "started: $(date -Is)"
	chronyc tracking 2> /dev/null | grep -E 'System time|Frequency' | sed 's/^/  /'
} >> "$ROOT/sweep.txt"

# Modes: offchain, onchain (with a size), and the non-record operations transfer (baseline:
# a plain balance transfer) and appointment (schedule_appointment), used for capacity per
# operation type.
label() {
	case $1 in
	onchain) echo "onchain-$2" ;;
	*) echo "$1" ;;
	esac
}
workload() {
	case $1 in
	offchain) echo record-offchain ;;
	onchain) echo record-onchain ;;
	*) echo "$1" ;;
	esac
}

for part in $PARTS; do
	case $part in
	crypto)
		node "$HERE/crypto_bench.mjs" --out "$ROOT/crypto.json" | tee "$ROOT/crypto.txt"
		;;
	erasure)
		NET=$HOME/runs/e5-erasure
		"$HERE/../network/launch.sh" $N "$NET" > "$ROOT/erasure-network.txt"
		node "$HERE/erasure.mjs" --size 4096 --out "$ROOT/erasure" > "$ROOT/erasure.log" 2>&1 \
			|| echo "erasure failed" | tee -a "$ROOT/failures.txt"
		"$HERE/../network/stop.sh" "$NET"
		tail -40 "$ROOT/erasure.log"
		;;
	fixed | capacity)
		for m in $MODES; do
			IFS=: read -r mode size caprate <<< "$m"
			if [[ $part == fixed ]]; then rate=5 dur=120 reps=$REPS_FIXED; else rate=$caprate dur=60 reps=$REPS_CAP; fi
			for rep in $(seq 1 "$reps"); do
				out="$ROOT/$part/$(label "$mode" "$size")/rep$rep"
				echo "=== $part $(label "$mode" "$size") rate=$rate rep=$rep -> $out"
				"$E1/run.sh" $N "$rate" "$dur" "$(workload "$mode")" "$out" "$size" \
					|| echo "run failed: $out" | tee -a "$ROOT/failures.txt"
			done
		done
		;;
	esac
done
echo "finished: $(date -Is)" >> "$ROOT/sweep.txt"
python3 "$HERE/../analysis/aggregate_e5.py" "$ROOT"
