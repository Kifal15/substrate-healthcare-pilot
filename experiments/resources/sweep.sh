#!/usr/bin/env bash
# Resource use of Substrate (3 authorities) and Fabric (matched profile) under the same load.
# Usage: sweep.sh            (env: RATES, REPS, DURATION, ROOT)
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"; EXP="$HERE/.."
RATES=${RATES:-"50 200"}; REPS=${REPS:-3}; DURATION=${DURATION:-120}
ROOT=${ROOT:-$HOME/results/resources/$(date +%Y%m%d-%H%M%S)}
mkdir -p "$ROOT"; echo "rates: $RATES reps: $REPS duration: $DURATION commit: $(git -C "$EXP/.." rev-parse HEAD 2>/dev/null)" > "$ROOT/sweep.txt"
for rate in $RATES; do for rep in $(seq 1 "$REPS"); do
	out="$ROOT/substrate/rate$rate/rep$rep"; mkdir -p "$out"; echo "=== substrate rate=$rate rep=$rep"
	python3 "$HERE/sample.py" "$out/resources.csv" & S=$!
	"$EXP/e1/run.sh" 3 "$rate" "$DURATION" record-offchain "$out" > "$out/run.log" 2>&1
	touch "$out/resources.csv.stop"; wait $S
	out="$ROOT/fabric/rate$rate/rep$rep"; mkdir -p "$out"; echo "=== fabric rate=$rate rep=$rep"
	sg docker -c "python3 '$HERE/sample.py' '$out/resources.csv' --docker" & S=$!
	sg docker -c "'$EXP/fabric/run.sh' matched $rate $DURATION record-offchain '$out'" > "$out/run.log" 2>&1
	touch "$out/resources.csv.stop"; wait $S
done; done
echo "finished: $(date -Iseconds)" >> "$ROOT/sweep.txt"; echo "ALL DONE $ROOT"
