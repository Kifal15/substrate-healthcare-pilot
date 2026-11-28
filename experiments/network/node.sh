#!/usr/bin/env bash
# Stop or restart one node of a network started by launch.sh.
#
# Usage: node.sh stop|start <run-dir> <index>
#
# start reuses the node's saved arguments, so it rejoins with the same keys and database.
set -euo pipefail
ACTION=${1:?stop|start}
RUN=${2:?run-dir}
I=${3:?index}
NODE=${NODE:-$HOME/healthchain/target/release/solochain-template-node}

case "$ACTION" in
stop)
	pid=$(cat "$RUN/node$I.pid")
	kill "$pid"
	for _ in $(seq 1 100); do
		kill -0 "$pid" 2> /dev/null || exit 0
		sleep 0.2
	done
	kill -9 "$pid" 2> /dev/null || true
	;;
start)
	mapfile -t args < "$RUN/node$I.args"
	"$NODE" "${args[@]}" >> "$RUN/node$I.log" 2>&1 &
	echo $! > "$RUN/node$I.pid"
	echo $! >> "$RUN/pids"
	;;
*)
	echo "usage: node.sh stop|start <run-dir> <index>" >&2
	exit 1
	;;
esac
