#!/usr/bin/env bash
# One Caliper cross-check run on a fresh matched-profile network.
#
# Usage: run.sh <out-dir>
#
# Caliper 0.6.0 is installed in ~/caliper (bound with `caliper bind --caliper-bind-sut fabric:2.4`).
# Needs the docker group (run under `sg docker -c ...` if the login predates it).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OUT=${1:?out}
CALIPER=${CALIPER:-$HOME/caliper}
NET=${NET:-$HOME/fabric/fabric-samples/hc-network}
mkdir -p "$OUT"

trap '"$HERE/../network.sh" down' EXIT
"$HERE/../network.sh" up matched | tee "$OUT/network.txt"

ORG1="$NET/organizations/peerOrganizations/org1.example.com"
cat > "$OUT/networkconfig.yaml" << EOF
name: healthchain-fabric
version: "2.0.0"
caliper:
  blockchain: fabric
channels:
  - channelName: healthchannel
    contracts:
      - id: healthcare
organizations:
  - mspid: Org1MSP
    identities:
      certificates:
        - name: User1
          clientPrivateKey:
            path: $ORG1/users/User1@org1.example.com/msp/keystore/priv_sk
          clientSignedCert:
            path: $ORG1/users/User1@org1.example.com/msp/signcerts/User1@org1.example.com-cert.pem
    connectionProfile:
      path: $ORG1/connection-org1.yaml
      discover: true
EOF

cp "$HERE/workload.js" "$HERE/benchmark.yaml" "$CALIPER/"
cd "$CALIPER"
npx caliper launch manager \
	--caliper-workspace "$CALIPER" \
	--caliper-networkconfig "$OUT/networkconfig.yaml" \
	--caliper-benchconfig benchmark.yaml \
	--caliper-flow-only-test \
	--caliper-report-path "$OUT/report.html" > "$OUT/caliper.log" 2>&1
# Keep Caliper's summary table (round, succ, fail, send rate, latencies, throughput).
grep -E "^\| (Name|offchain)" "$OUT/caliper.log" | sort -u | tee "$OUT/summary.txt"
