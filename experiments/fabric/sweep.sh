#!/usr/bin/env bash
# Fabric baseline sweep, mirroring the Substrate experiments. One fresh network per run.
#
#   rates     off-chain records, matched profile, offered rate sweep (E1 counterpart)
#   default   off-chain records, stock test-network profile, a few rates (transparency)
#   fixed     every record mode at 5 tx/s (E5a counterpart)
#   capacity  each mode and appointments, overloaded for 60 s (E5b / E1b counterpart);
#             capacity here is the sustained committed rate, since Fabric cuts blocks early
#             when full rather than having a fixed per-slot budget
#   caliper   Caliper 0.6.0 cross-check rounds (50/200/400 tx/s)
#
# Override with environment variables, e.g. PARTS="rates" RATES="50 100" REPS=1 sweep.sh
# Needs the docker group (run under `sg docker -c ...` if the login predates it).
set -uo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PARTS=${PARTS:-"rates default fixed capacity caliper"}
REPS=${REPS:-3}
RATES=${RATES:-"10 25 50 100 200 400 600 800 1000"}
DEFAULT_RATES=${DEFAULT_RATES:-"10 50 200"}
DURATION=${DURATION:-120}
# mode:size:capacity-rate
MODES=${MODES:-"offchain:0:1500 onchain:1024:1200 onchain:4096:800 onchain:16384:300 onchain:65536:80"}
CAP_EXTRA=${CAP_EXTRA:-"appointment:0:1500"}
ROOT=${ROOT:-$HOME/results/fabric/$(date +%Y%m%d-%H%M%S)}

mkdir -p "$ROOT"
{
	echo "--- fabric pass"
	echo "commit: $(git -C "$HERE/../.." rev-parse HEAD)"
	echo "fabric: 2.5.16  ca: 1.5.22  fabric-samples: $(git -C "$HOME/fabric/fabric-samples" rev-parse HEAD)"
	echo "parts: $PARTS  reps: $REPS  duration: $DURATION  rates: $RATES  default rates: $DEFAULT_RATES"
	echo "modes: $MODES  extra capacity: $CAP_EXTRA"
	echo "started: $(date -Is)"
	chronyc tracking 2> /dev/null | grep -E 'System time|Frequency' | sed 's/^/  /'
} >> "$ROOT/sweep.txt"

label() { case $1 in onchain) echo "onchain-$2" ;; *) echo "$1" ;; esac; }
workload() { case $1 in offchain) echo record-offchain ;; onchain) echo record-onchain ;; *) echo "$1" ;; esac; }
one() { # profile rate duration workload out size
	echo "=== $5"
	"$HERE/run.sh" "$1" "$2" "$3" "$4" "$5" "$6" || echo "run failed: $5" | tee -a "$ROOT/failures.txt"
}

for part in $PARTS; do
	case $part in
	rates)
		for rate in $RATES; do for rep in $(seq 1 "$REPS"); do
			one matched "$rate" "$DURATION" record-offchain "$ROOT/rates/matched/rate$rate/rep$rep" 0
		done; done
		;;
	default)
		for rate in $DEFAULT_RATES; do for rep in $(seq 1 "$REPS"); do
			one default "$rate" "$DURATION" record-offchain "$ROOT/rates/default/rate$rate/rep$rep" 0
		done; done
		;;
	fixed)
		for m in $MODES; do
			IFS=: read -r mode size _ <<< "$m"
			for rep in $(seq 1 "$REPS"); do
				one matched 5 120 "$(workload "$mode")" "$ROOT/fixed/$(label "$mode" "$size")/rep$rep" "$size"
			done
		done
		;;
	capacity)
		for m in $MODES $CAP_EXTRA; do
			IFS=: read -r mode size caprate <<< "$m"
			for rep in $(seq 1 "$REPS"); do
				one matched "$caprate" 60 "$(workload "$mode")" "$ROOT/capacity/$(label "$mode" "$size")/rep$rep" "$size"
			done
		done
		;;
	caliper)
		for rep in $(seq 1 "$REPS"); do
			echo "=== caliper rep$rep"
			"$HERE/caliper/run.sh" "$ROOT/caliper/rep$rep" || echo "run failed: caliper rep$rep" | tee -a "$ROOT/failures.txt"
		done
		;;
	esac
done
echo "finished: $(date -Is)" >> "$ROOT/sweep.txt"
python3 "$HERE/../analysis/aggregate_fabric.py" "$ROOT"
