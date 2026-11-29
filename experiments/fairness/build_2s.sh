#!/usr/bin/env bash
# Build the node variant with 2 s blocks used in Section 5.8 (Table 19), next to the normal one.
#
# Block time 6 s -> 2 s, and the per-block computation (2 s -> 2/3 s of weight) and size
# (5 MiB -> 5/3 MiB) limits divided by 3, so the budget per second, and so the capacity, stays
# the same. The source is restored afterwards; the binary is written to ~/bin/node-2s.
set -euo pipefail
cd "$(dirname "$0")/../.."
cp runtime/src/lib.rs /tmp/lib.rs.orig
cp runtime/src/configs/mod.rs /tmp/mod.rs.orig
restore() { cp /tmp/lib.rs.orig runtime/src/lib.rs; cp /tmp/mod.rs.orig runtime/src/configs/mod.rs; }
trap restore EXIT
sed -i 's/pub const MILLI_SECS_PER_BLOCK: u64 = 6000;/pub const MILLI_SECS_PER_BLOCK: u64 = 2000;/' runtime/src/lib.rs
sed -i 's/Weight::from_parts(2u64 \* WEIGHT_REF_TIME_PER_SECOND, u64::MAX)/Weight::from_parts(2u64 * WEIGHT_REF_TIME_PER_SECOND \/ 3, u64::MAX)/' runtime/src/configs/mod.rs
sed -i 's/BlockLength::max_with_normal_ratio(5 \* 1024 \* 1024, NORMAL_DISPATCH_RATIO)/BlockLength::max_with_normal_ratio(5 * 1024 * 1024 \/ 3, NORMAL_DISPATCH_RATIO)/' runtime/src/configs/mod.rs
grep -q "MILLI_SECS_PER_BLOCK: u64 = 2000" runtime/src/lib.rs
grep -q "WEIGHT_REF_TIME_PER_SECOND / 3" runtime/src/configs/mod.rs
grep -q "1024 / 3" runtime/src/configs/mod.rs
cargo build --release -p solochain-template-node
mkdir -p "$HOME/bin"
cp target/release/solochain-template-node "$HOME/bin/node-2s"
echo "built $HOME/bin/node-2s; rebuild the 6 s node with: cargo build --release"
