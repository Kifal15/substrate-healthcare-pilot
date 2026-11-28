#!/usr/bin/env bash
# Poll every node of a local network once per second until killed.
#
# Usage: probe.sh <N> <out.csv>
#
# Columns: epochMs, node, best, finalized, rpcMs. rpcMs is the round-trip time of the
# chain_getHeader call; a node that does not answer within 2 s is logged as "down".
set -uo pipefail
N=${1:?N}
OUT=${2:?out.csv}
echo "epochMs,node,best,finalized,rpcMs" > "$OUT"

call() {
	curl -s -m 2 -o "$3" -w '%{time_total}' -H 'Content-Type: application/json' \
		-d "{\"id\":1,\"jsonrpc\":\"2.0\",\"method\":\"$2\",\"params\":${4:-[]}}" \
		"http://127.0.0.1:$((9944 + $1))"
}

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
while true; do
	for ((i = 0; i < N; i++)); do
		t=$(date +%s%3N)
		if secs=$(call "$i" chain_getHeader "$TMP/best$i"); then
			best=$(($(jq -r '.result.number // "0"' "$TMP/best$i" 2> /dev/null || echo 0)))
			fin=""
			if call "$i" chain_getFinalizedHead "$TMP/fh$i" > /dev/null; then
				fh=$(jq -r '.result // empty' "$TMP/fh$i" 2> /dev/null)
				if [[ -n "$fh" ]] && call "$i" chain_getHeader "$TMP/fin$i" "[\"$fh\"]" > /dev/null; then
					fin=$(($(jq -r '.result.number // "0"' "$TMP/fin$i" 2> /dev/null || echo 0)))
				fi
			fi
			echo "$t,$i,$best,$fin,$(awk -v s="$secs" 'BEGIN { printf "%.1f", s * 1000 }')" >> "$OUT"
		else
			echo "$t,$i,,,down" >> "$OUT"
		fi
	done
	sleep 1
done
