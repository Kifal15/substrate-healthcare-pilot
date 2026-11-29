#!/usr/bin/env bash
# Fresh Fabric 2.5 network for the baseline, with the healthcare chaincode deployed.
#
# Usage: network.sh up <profile> | down
#
# Topology is the stock fabric-samples test network: two organisations with one peer each
# (LevelDB state), one etcdraft orderer, TLS on. Endorsement policy is the lifecycle default
# (majority of organisations, i.e. both peers endorse).
#
# Profiles set the orderer's block cutting:
#   raft4     the matched settings on a network of four etcdraft orderers (orderer..orderer4),
#             so that ordering survives one crashed orderer; used for the fault tests
#   default   stock test network: BatchTimeout 2s, MaxMessageCount 10, PreferredMaxBytes 512 KB
#   matched   block budget comparable to Substrate's 3.75 MiB normal-class limit:
#             BatchTimeout 2s, MaxMessageCount 2000, PreferredMaxBytes 4 MB, AbsoluteMaxBytes 10 MB;
#             and the peers' gateway concurrency limit raised from 500 to 5000 in-flight requests
#             (comparable to the larger transaction pool used on the Substrate nodes)
#
# Needs the docker group (run under `sg docker -c ...` if the login predates it).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SAMPLES=${SAMPLES:-$HOME/fabric/fabric-samples}
NET="$SAMPLES/hc-network"
CHANNEL=healthchannel
CC_NAME=healthcare

ACTION=${1:?up <profile> | down}
case "$ACTION" in
down)
	[[ -d "$NET" ]] && (cd "$NET" && ./network.sh down > /dev/null 2>&1)
	exit 0
	;;
up) ;;
*) echo "usage: network.sh up <default|matched> | down" >&2; exit 1 ;;
esac
PROFILE=${2:?profile: default|matched|raft4}
BFTFLAG=""

[[ -d "$NET" ]] && (cd "$NET" && ./network.sh down > /dev/null 2>&1 || true)
rm -rf "$NET"
cp -r "$SAMPLES/test-network" "$NET"
cd "$NET"

case "$PROFILE" in
default) ;;
matched)
	python3 - configtx/configtx.yaml << 'EOF'
import re, sys
p = sys.argv[1]
s = open(p).read()
s, n1 = re.subn(r"MaxMessageCount: \d+", "MaxMessageCount: 2000", s)
s, n2 = re.subn(r"AbsoluteMaxBytes: \d+ MB", "AbsoluteMaxBytes: 10 MB", s)
s, n3 = re.subn(r"PreferredMaxBytes: \d+ KB", "PreferredMaxBytes: 4096 KB", s)
assert n1 and n2 and n3, (n1, n2, n3)
open(p, "w").write(s)
EOF
	python3 - compose/compose-test-net.yaml << 'EOF'
import sys
p = sys.argv[1]
s = open(p).read()
anchor = "      - CORE_PEER_TLS_ENABLED=true\n"
n = s.count(anchor)
assert n >= 2, n  # both peers
s = s.replace(anchor, anchor + "      - CORE_PEER_LIMITS_CONCURRENCY_GATEWAYSERVICE=5000\n")
open(p, "w").write(s)
EOF
	;;
raft4)
	python3 "$HERE/raft4_patch.py" "$NET"
	BFTFLAG=-bft
	;;
*) echo "unknown profile $PROFILE" >&2; exit 1 ;;
esac
grep -E "BatchTimeout|MaxMessageCount|AbsoluteMaxBytes|PreferredMaxBytes" configtx/configtx.yaml | sed 's/^ */  /'
# grep -c exits 1 when nothing matches (the default profile), which set -e would treat as fatal.
echo "  peers with raised gateway limit: $(grep -c "GATEWAYSERVICE" compose/compose-test-net.yaml || true)"

./network.sh up createChannel ${BFTFLAG:-} -c "$CHANNEL" > "$NET/up.log" 2>&1 || { tail -30 "$NET/up.log"; exit 1; }
./network.sh deployCC -c "$CHANNEL" -ccn "$CC_NAME" -ccp "$HERE/chaincode" -ccl go > "$NET/deploy.log" 2>&1 \
	|| { tail -30 "$NET/deploy.log"; exit 1; }
echo "fabric network up: profile=$PROFILE channel=$CHANNEL chaincode=$CC_NAME"
