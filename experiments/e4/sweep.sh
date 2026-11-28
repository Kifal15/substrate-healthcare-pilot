#!/usr/bin/env bash
# E4: consensus fault tolerance, availability under excess load, and the sudo retest, all on
# the local test network.
#
#   faults    stop f of N authorities mid-run, then restart them (CASES = N:f pairs)
#   overload  ~2x capacity through one node's RPC vs spread over all nodes
#   sudo      privileged state deletion vs finalized history
#
# Override with environment variables, e.g. PARTS="faults" REPS=1 sweep.sh
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PARTS=${PARTS:-"sudo faults overload"}
REPS=${REPS:-3}
# One case at each N's tolerance limit and one beyond it (GRANDPA needs > 2/3 online).
CASES=${CASES:-"3:1 5:1 5:2 7:2 7:3"}
ROOT=${ROOT:-$HOME/results/e4/$(date +%Y%m%d-%H%M%S)}

mkdir -p "$ROOT"
{
	echo "--- e4 pass"
	echo "commit: $(git -C "$HERE/../.." rev-parse HEAD)"
	echo "parts: $PARTS  reps: $REPS  fault cases: $CASES"
	echo "started: $(date -Is)"
	chronyc tracking 2> /dev/null | grep -E 'System time|Frequency' | sed 's/^/  /'
} >> "$ROOT/sweep.txt"

for part in $PARTS; do
	case $part in
	sudo)
		NET=$HOME/runs/e4-sudo
		"$HERE/../network/launch.sh" 3 "$NET" > "$ROOT/sudo-network.txt"
		node "$HERE/sudo_delete.mjs" --out "$ROOT/sudo" > "$ROOT/sudo.log" 2>&1 \
			|| echo "sudo test failed" | tee -a "$ROOT/failures.txt"
		"$HERE/../network/stop.sh" "$NET"
		;;
	faults)
		for c in $CASES; do
			IFS=: read -r n f <<< "$c"
			for rep in $(seq 1 "$REPS"); do
				out="$ROOT/faults/n$n-f$f/rep$rep"
				echo "=== faults N=$n f=$f rep=$rep -> $out"
				"$HERE/faults.sh" "$n" "$f" "$out" || echo "run failed: $out" | tee -a "$ROOT/failures.txt"
			done
		done
		;;
	overload)
		for target in single all; do
			for rep in $(seq 1 "$REPS"); do
				out="$ROOT/overload/$target/rep$rep"
				echo "=== overload target=$target rep=$rep -> $out"
				"$HERE/overload.sh" "$target" "$out" || echo "run failed: $out" | tee -a "$ROOT/failures.txt"
			done
		done
		;;
	esac
done
echo "finished: $(date -Is)" >> "$ROOT/sweep.txt"
python3 "$HERE/../analysis/aggregate_e4.py" "$ROOT"
