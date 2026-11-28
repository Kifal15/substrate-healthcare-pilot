#!/usr/bin/env bash
# Start a fresh local network of N authority nodes (Aura block production + GRANDPA finality).
#
# Usage: launch.sh <N: 3|5|7> [run-dir]
#
# Node i uses dev key KEYS[i], p2p port 30333+i, RPC port 9944+i, Prometheus port 9615+i.
# Node 0 has a fixed network key and is the bootnode for the others. The script returns once
# every node sees N-1 peers and the chain has finalized a block.
set -euo pipefail

N=${1:?usage: launch.sh <3|5|7> [run-dir]}
RUN=${2:-$HOME/runs/net-$N}
NODE=${NODE:-$HOME/healthchain/target/release/solochain-template-node}
# Transaction pool sized for load tests (defaults: 8192 txs / 20 MiB). Reported in the paper.
POOL_LIMIT=${POOL_LIMIT:-50000}
POOL_KBYTES=${POOL_KBYTES:-1048576}
KEYS=(alice bob charlie dave eve ferdie one)

case "$N" in 3 | 5 | 7) ;; *) echo "N must be 3, 5 or 7" >&2; exit 1 ;; esac

if [[ -f "$RUN/pids" ]]; then
	"$(dirname "$0")/stop.sh" "$RUN" || true
fi
rm -rf "$RUN"
mkdir -p "$RUN"

printf '%s' 0000000000000000000000000000000000000000000000000000000000000001 > "$RUN/node0.key"
PEER0=$("$NODE" key inspect-node-key --file "$RUN/node0.key")
BOOTNODE="/ip4/127.0.0.1/tcp/30333/p2p/$PEER0"

for ((i = 0; i < N; i++)); do
	args=(
		--chain "local-$N"
		--base-path "$RUN/node$i"
		"--${KEYS[$i]}"
		--name "node$i"
		--port $((30333 + i))
		--rpc-port $((9944 + i))
		--prometheus-port $((9615 + i))
		--rpc-cors all
		--rpc-max-connections 1000
		--rpc-max-subscriptions-per-connection 16384
		--pool-limit "$POOL_LIMIT"
		--pool-kbytes "$POOL_KBYTES"
		--allow-private-ip
		--discover-local
		--no-telemetry
	)
	if ((i == 0)); then
		args+=(--node-key-file "$RUN/node0.key")
	else
		args+=(--bootnodes "$BOOTNODE" --unsafe-force-node-key-generation)
	fi
	# Keep each node's arguments so node.sh can restart it with the same identity and database.
	printf '%s\n' "${args[@]}" > "$RUN/node$i.args"
	"$NODE" "${args[@]}" > "$RUN/node$i.log" 2>&1 &
	echo $! > "$RUN/node$i.pid"
	echo $! >> "$RUN/pids"
done

rpc() {
	curl -s -m 2 -H 'Content-Type: application/json' \
		-d "{\"id\":1,\"jsonrpc\":\"2.0\",\"method\":\"$2\",\"params\":${3:-[]}}" \
		"http://127.0.0.1:$((9944 + $1))"
}

echo "waiting for $N nodes to peer and finalize..."
for _ in $(seq 1 120); do
	ready=0
	for ((i = 0; i < N; i++)); do
		peers=$(rpc "$i" system_health | jq -r '.result.peers // 0' 2> /dev/null || echo 0)
		((peers >= N - 1)) && ready=$((ready + 1))
	done
	fin=$(rpc 0 chain_getFinalizedHead | jq -r '.result // empty' 2> /dev/null || true)
	finnum=0
	if [[ -n "$fin" ]]; then
		finnum=$(($(rpc 0 chain_getHeader "[\"$fin\"]" | jq -r '.result.number')))
	fi
	if ((ready == N && finnum >= 1)); then
		echo "network up: $N authorities, finalized #$finnum, run dir $RUN"
		exit 0
	fi
	sleep 1
done
echo "network did not become ready in 120 s (peered: $ready/$N, finalized #$finnum)" >&2
exit 1
