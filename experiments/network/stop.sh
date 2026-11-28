#!/usr/bin/env bash
# Stop the nodes started by launch.sh. Usage: stop.sh <run-dir>
set -uo pipefail
RUN=${1:?usage: stop.sh <run-dir>}
[[ -f "$RUN/pids" ]] || exit 0
while read -r pid; do
	kill "$pid" 2> /dev/null
done < "$RUN/pids"
for _ in $(seq 1 30); do
	alive=0
	while read -r pid; do kill -0 "$pid" 2> /dev/null && alive=1; done < "$RUN/pids"
	((alive == 0)) && break
	sleep 1
done
while read -r pid; do kill -9 "$pid" 2> /dev/null; done < "$RUN/pids"
rm -f "$RUN/pids"
