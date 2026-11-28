#!/usr/bin/env bash
# Stop the nodes started by launch_ns.sh and remove its namespaces and bridge. Must run as root.
# Usage: stop_ns.sh <run-dir>
set -uo pipefail
RUN=${1:?usage: stop_ns.sh <run-dir>}
namespaces() { ip netns list 2> /dev/null | awk '/^hc[0-9]+/ {print $1}'; }

# Kill every process inside the experiment namespaces (the recorded PIDs are only the
# `ip netns exec` wrappers), wait for clean shutdown, then force the stragglers.
for ns in $(namespaces); do
	for pid in $(ip netns pids "$ns" 2> /dev/null); do kill "$pid" 2> /dev/null; done
done
for _ in $(seq 1 30); do
	alive=0
	for ns in $(namespaces); do [[ -n "$(ip netns pids "$ns" 2> /dev/null)" ]] && alive=1; done
	((alive == 0)) && break
	sleep 1
done
for ns in $(namespaces); do
	for pid in $(ip netns pids "$ns" 2> /dev/null); do kill -9 "$pid" 2> /dev/null; done
	ip netns del "$ns"
done
ip link del hcbr0 2> /dev/null
rm -f "$RUN/pids"
exit 0
