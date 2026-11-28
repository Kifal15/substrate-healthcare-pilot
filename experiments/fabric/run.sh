#!/usr/bin/env bash
# One Fabric baseline run on a fresh network: bring it up, apply load, keep logs, tear down.
#
# Usage: run.sh <profile: default|matched> <rate tx/s> <duration s> <workload> <out-dir> [size]
#
# Needs the docker group (run under `sg docker -c ...` if the login predates it).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
PROFILE=${1:?profile}; RATE=${2:?rate}; DURATION=${3:?duration}; WORKLOAD=${4:?workload}; OUT=${5:?out}
SIZE=${6:-1024}
mkdir -p "$OUT"

cleanup() {
	for c in peer0.org1.example.com peer0.org2.example.com orderer.example.com; do
		docker logs --tail 200 "$c" > "$OUT/$c.log.tail" 2>&1 || true
	done
	"$HERE/network.sh" down
}
trap cleanup EXIT

"$HERE/network.sh" up "$PROFILE" | tee "$OUT/network.txt"
docker ps --format '{{.Image}} {{.Names}}' > "$OUT/containers.txt"

node "$HERE/loadgen-fabric.mjs" \
	--rate "$RATE" \
	--duration "$DURATION" \
	--workload "$WORKLOAD" \
	--size "$SIZE" \
	--out "$OUT" \
	--label "fabric profile=$PROFILE rate=$RATE workload=$WORKLOAD size=$SIZE" 2>&1 | tee "$OUT/loadgen.log"
