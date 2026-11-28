#!/usr/bin/env bash
# E6: effect of network delay and authority count on latency and throughput.
# Must run as root (see run.sh). Results are owned by RUN_AS.
#
# Delay 0 is a control: the same namespaced setup without netem, to compare with E1.
# Override with environment variables, e.g. DELAYS="25" REPS=1 sweep.sh
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
RUN_AS=${RUN_AS:-${SUDO_USER:-$USER}}
AUTHORITIES=${AUTHORITIES:-"3 5 7"}
DELAYS=${DELAYS:-"0 25 100"}
RATE=${RATE:-50}
REPS=${REPS:-3}
DURATION=${DURATION:-120}
ROOT=${ROOT:-/home/$RUN_AS/results/e6/$(date +%Y%m%d-%H%M%S)}

mkdir -p "$ROOT"
chown "$RUN_AS:$RUN_AS" "$ROOT"
{
	echo "--- e6 pass"
	echo "commit: $(runuser -u "$RUN_AS" -- git -C "$HERE/../.." rev-parse HEAD 2> /dev/null || echo unknown)"
	echo "authorities: $AUTHORITIES  delays (one-way ms, p2p only): $DELAYS"
	echo "rate: $RATE  reps: $REPS  duration: $DURATION"
	echo "started: $(date -Is)"
	chronyc tracking 2> /dev/null | grep -E 'System time|Frequency' | sed 's/^/  /'
} >> "$ROOT/sweep.txt"

for delay in $DELAYS; do
	for n in $AUTHORITIES; do
		for rep in $(seq 1 "$REPS"); do
			out="$ROOT/d$delay/n$n/rep$rep"
			echo "=== delay=${delay}ms N=$n rep=$rep -> $out"
			"$HERE/run.sh" "$n" "$delay" "$RATE" "$DURATION" "$out" \
				|| echo "run failed: $out" | tee -a "$ROOT/failures.txt"
		done
	done
done
echo "finished: $(date -Is)" >> "$ROOT/sweep.txt"
chown -R "$RUN_AS:$RUN_AS" "$ROOT"
runuser -u "$RUN_AS" -- python3 "$HERE/../analysis/aggregate_e6.py" "$ROOT"
