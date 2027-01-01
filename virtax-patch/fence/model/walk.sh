#!/usr/bin/env bash
# Build the model and run it. It is a test inside openraft 0.10.1, with our fence.rs beside it.
#   walk.sh build FOLDER                     makes FOLDER/walk
#   FOLDER/walk one_walk --ignored --nocapture   runs one walk, with the limits the environment gives
# MODEL_MISTAKE names a planted mistake. MODEL_NEW=1 starts with three empty nodes.
# MODEL_TERMS, MODEL_WRITES, MODEL_CRASHES and MODEL_LOSSES are the limits.
# MODEL_UPGRADE=1 starts from the released build. MODEL_PART=1 lets it run on an emptied disk.
# MODEL_SETTLE=n looks at every nth state for whether the cluster can still come to rest.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
[[ ${1:-} == build && -n ${2:-} ]] || { sed -n '2,10s/^# \{0,1\}//p' "$0"; exit 2; }
mkdir -p "$2"; out=$(cd "$2" && pwd)
crate=openraft-0.10.1
if [[ ! -d $out/$crate ]]; then
    curl -fsSL --retry 4 "https://static.crates.io/crates/openraft/$crate.crate" -o "$out/$crate.crate"
    echo "d327a24b1daed791b4aaf14f6f6b5a23abf7b1952afad6f091e8fc5f71403222  $out/$crate.crate" | shasum -a 256 --check
    tar -xzf "$out/$crate.crate" -C "$out"
    printf '\n#[cfg(test)]\nextern crate self as openraft;\n#[cfg(test)]\nmod fence_model;\n' >>"$out/$crate/src/lib.rs"
fi
# fence.rs and its tests come out of the patch itself, so the model cannot walk another version of them.
taken=$(mktemp -d); trap 'rm -rf "$taken"' EXIT
git -C "$taken" init -q
git -C "$taken" apply --include='cluster/src/raft/fence.rs' --include='cluster/src/raft/fence/tests.rs' "$here/../fence.patch"
cp "$taken/cluster/src/raft/fence.rs" "$taken/cluster/src/raft/fence/tests.rs" "$here/fence_model.rs" "$out/$crate/src/"
cd "$out/$crate"
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$out/target} CARGO_PROFILE_TEST_DEBUG=0
cargo test --release --lib --features serde --no-run 2>&1 | tee "$out/build.log"
built=$(sed -n 's/.*Executable unittests src\/lib.rs (\(.*\))$/\1/p' "$out/build.log")
cp "$built" "$out/walk"
