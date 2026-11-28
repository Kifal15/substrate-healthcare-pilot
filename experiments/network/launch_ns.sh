#!/usr/bin/env bash
# Start a fresh local network of N authorities, each in its own network namespace, with an
# emulated one-way delay on peer-to-peer traffic. Must run as root.
#
# Usage: launch_ns.sh <N: 3|5|7> <delay-ms> [run-dir]
#
# Topology: namespace hc<i> holds node i with address 10.77.0.<10+i>/24 on eth0, linked by a
# veth pair to bridge hcbr0 (10.77.0.1) in the root namespace, where the load generator runs.
# In each namespace, egress traffic to or from TCP port 30333 (libp2p) goes through
# netem delay <delay-ms>; everything else, including RPC on 9944, is not delayed. A message
# between two nodes therefore takes <delay-ms> extra one way (2x round trip), while the client's
# own measurements are not inflated.
#
# Nodes run as RUN_AS (default: the user who ran sudo), not root. stop_ns.sh tears everything down.
set -euo pipefail

N=${1:?usage: launch_ns.sh <3|5|7> <delay-ms> [run-dir]}
DELAY=${2:?delay-ms}
RUN=${3:-/home/${RUN_AS:-${SUDO_USER:-$USER}}/runs/ns-net-$N}
RUN_AS=${RUN_AS:-${SUDO_USER:-$USER}}
NODE=${NODE:-/home/$RUN_AS/healthchain/target/release/solochain-template-node}
POOL_LIMIT=${POOL_LIMIT:-50000}
POOL_KBYTES=${POOL_KBYTES:-1048576}
KEYS=(alice bob charlie dave eve ferdie one)
BR=hcbr0
HERE="$(cd "$(dirname "$0")" && pwd)"

[[ $EUID -eq 0 ]] || { echo "launch_ns.sh must run as root" >&2; exit 1; }
case "$N" in 3 | 5 | 7) ;; *) echo "N must be 3, 5 or 7" >&2; exit 1 ;; esac

"$HERE/stop_ns.sh" "$RUN" > /dev/null 2>&1 || true
rm -rf "$RUN"
mkdir -p "$RUN"
chown "$RUN_AS:$RUN_AS" "$RUN"

ip link add "$BR" type bridge
ip addr add 10.77.0.1/24 dev "$BR"
ip link set "$BR" up

for ((i = 0; i < N; i++)); do
	ns=hc$i
	ip netns add "$ns"
	ip link add "vhc$i" type veth peer name eth0 netns "$ns"
	ip link set "vhc$i" master "$BR"
	ip link set "vhc$i" up
	ip -n "$ns" addr add "10.77.0.$((10 + i))/24" dev eth0
	ip -n "$ns" link set eth0 up
	ip -n "$ns" link set lo up
	if ((DELAY > 0)); then
		# prio qdisc: unmatched traffic keeps the default bands; libp2p traffic goes to band 3,
		# which has the netem delay.
		ip netns exec "$ns" tc qdisc add dev eth0 root handle 1: prio bands 3
		ip netns exec "$ns" tc qdisc add dev eth0 parent 1:3 handle 30: netem delay "${DELAY}ms"
		ip netns exec "$ns" tc filter add dev eth0 parent 1:0 protocol ip prio 1 u32 \
			match ip dport 30333 0xffff flowid 1:3
		ip netns exec "$ns" tc filter add dev eth0 parent 1:0 protocol ip prio 1 u32 \
			match ip sport 30333 0xffff flowid 1:3
	fi
done
echo "$N $DELAY" > "$RUN/topology"

printf '%s' 0000000000000000000000000000000000000000000000000000000000000001 > "$RUN/node0.key"
chown "$RUN_AS:$RUN_AS" "$RUN/node0.key"
PEER0=$(runuser -u "$RUN_AS" -- "$NODE" key inspect-node-key --file "$RUN/node0.key")
BOOTNODE="/ip4/10.77.0.10/tcp/30333/p2p/$PEER0"

for ((i = 0; i < N; i++)); do
	args=(
		--chain "local-$N"
		--base-path "$RUN/node$i"
		"--${KEYS[$i]}"
		--name "node$i"
		--listen-addr /ip4/0.0.0.0/tcp/30333
		--rpc-port 9944
		--rpc-external
		--rpc-cors all
		--rpc-max-connections 1000
		--rpc-max-subscriptions-per-connection 16384
		--pool-limit "$POOL_LIMIT"
		--pool-kbytes "$POOL_KBYTES"
		--allow-private-ip
		--discover-local
		--no-prometheus
		--no-telemetry
	)
	if ((i == 0)); then
		args+=(--node-key-file "$RUN/node0.key")
	else
		args+=(--bootnodes "$BOOTNODE" --unsafe-force-node-key-generation)
	fi
	ip netns exec "hc$i" runuser -u "$RUN_AS" -- "$NODE" "${args[@]}" > "$RUN/node$i.log" 2>&1 &
	echo $! >> "$RUN/pids"
done
chown "$RUN_AS:$RUN_AS" "$RUN"/*.log "$RUN/pids" "$RUN/topology"

rpc() {
	curl -s -m 2 -H 'Content-Type: application/json' \
		-d "{\"id\":1,\"jsonrpc\":\"2.0\",\"method\":\"$2\",\"params\":${3:-[]}}" \
		"http://10.77.0.$((10 + $1)):9944"
}

echo "waiting for $N namespaced nodes (delay ${DELAY} ms) to peer and finalize..."
for _ in $(seq 1 180); do
	ready=0
	for ((i = 0; i < N; i++)); do
		peers=$(rpc "$i" system_health | jq -r '.result.peers // 0' 2> /dev/null || echo 0)
		((peers >= N - 1)) && ready=$((ready + 1))
	done
	fin=$(rpc 0 chain_getFinalizedHead | jq -r '.result // empty' 2> /dev/null || true)
	finnum=0
	[[ -n "$fin" ]] && finnum=$(($(rpc 0 chain_getHeader "[\"$fin\"]" | jq -r '.result.number // "0"')))
	if ((ready == N && finnum >= 1)); then
		echo "network up: $N authorities, delay ${DELAY} ms, finalized #$finnum, run dir $RUN"
		exit 0
	fi
	sleep 1
done
echo "network did not become ready in 180 s (peered: $ready/$N, finalized #$finnum)" >&2
exit 1
