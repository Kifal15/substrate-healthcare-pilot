#!/usr/bin/env bash
# E1 sweep: authorities x offered rate x repetitions, one fresh chain per run.
#
# Override any list with an environment variable, e.g.
#   AUTHORITIES="3" RATES="50 100" REPS=3 DURATION=60 sweep.sh
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
AUTHORITIES=${AUTHORITIES:-"3 5 7"}
RATES=${RATES:-"10 25 50 100 200 400"}
REPS=${REPS:-5}
DURATION=${DURATION:-120}
WORKLOAD=${WORKLOAD:-record-offchain}
SIZE=${SIZE:-1024}
ROOT=${ROOT:-$HOME/results/e1/$(date +%Y%m%d-%H%M%S)-$WORKLOAD}

mkdir -p "$ROOT"
# Append, so reruns into the same root keep the record of earlier passes.
{
	echo "--- sweep pass"
	echo "commit: $(git -C "$HERE/../.." rev-parse HEAD)"
	echo "authorities: $AUTHORITIES"
	echo "rates: $RATES"
	echo "reps: $REPS  duration: $DURATION  workload: $WORKLOAD  size: $SIZE"
	echo "started: $(date -Is)"
	echo "clock (chronyc tracking):"
	chronyc tracking 2> /dev/null | sed 's/^/  /' || echo "  chrony not available"
} >> "$ROOT/sweep.txt"

for n in $AUTHORITIES; do
	for rate in $RATES; do
		for rep in $(seq 1 "$REPS"); do
			out="$ROOT/n$n/rate$rate/rep$rep"
			echo "=== N=$n rate=$rate rep=$rep -> $out"
			"$HERE/run.sh" "$n" "$rate" "$DURATION" "$WORKLOAD" "$out" "$SIZE" \
				|| echo "run failed: $out" | tee -a "$ROOT/failures.txt"
		done
	done
done
echo "finished: $(date -Is)" >> "$ROOT/sweep.txt"
python3 "$HERE/../analysis/aggregate.py" "$ROOT"
