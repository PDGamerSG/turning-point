#!/usr/bin/env bash
# Get the released Virtax 0.1.30 and build its control program with the fence, on Linux.
#   build.sh released FOLDER    the released virtax-control and vx, checked by their sums
#   build.sh fence FOLDER       virtax-control from the same source with fence.patch, built as a release
#   build.sh source FOLDER      only the source with the patch
#   build.sh test FOLDER        the same source, and Virtax's own tests of the crate the patch changes
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
what=${1:-} out=${2:-}
[[ -n $out ]] || { sed -n '2,6s/^# \{0,1\}//p' "$0"; exit 2; }
mkdir -p "$out"; out=$(cd "$out" && pwd)
case $(uname -m) in
    x86_64) arch=x86_64 ;;
    aarch64 | arm64) arch=aarch64 ;;
    *) echo "not for $(uname -m)" >&2; exit 1 ;;
esac

if [[ $what == released ]]; then
    from=https://github.com/boxd-sh/virtax/releases/download/v0.1.30
    cd "$out"
    for file in virtax-server-linux-$arch.tar.gz vx-linux-$arch.tar.gz; do
        curl -fsSL --retry 4 --retry-all-errors "$from/$file" -o "$file"
        grep -F "  $file" "$here/SHA256SUMS" | sha256sum --check
        tar -xzf "$file"
    done
    ls -l bin/virtax-control vx
    exit
fi

[[ $what == fence || $what == source || $what == test ]] || { echo "released, fence, source or test" >&2; exit 2; }
source=$out/virtax
if [[ ! -d $source ]]; then
    git clone --quiet --depth 1 --branch v0.1.30 https://github.com/boxd-sh/virtax "$source"
    cd "$source"
    commit=$(git rev-parse HEAD)
    [[ $commit == ffa62d95155b3dc170f036f0379750c07e4de904 ]] || { echo "Unexpected tag commit $commit"; exit 1; }
    git apply --index "$here/fence.patch"
fi
[[ $what == source ]] && exit
cd "$source"
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-$out/target}
if [[ $what == test ]]; then
    cargo fmt -p virtax-cluster -p virtax-control --check
    # One of the tests asks cargo for the crates of every platform, and may not fetch them itself.
    cargo fetch --locked
    # The compiler overflows its usual stack on some of the tests.
    export RUST_MIN_STACK=67108864 CARGO_PROFILE_TEST_DEBUG=0 CARGO_PROFILE_DEV_DEBUG=0
    known=a_control_node_that_takes_no_connection_holds_no_proposal_up
    git apply --reverse --index "$here/fence.patch"
    cargo test --locked -p virtax-cluster --test proposing -- --exact $known
    echo "Without the patch $known passes."
    git apply --index "$here/fence.patch"
    cargo clippy --locked -p virtax-cluster -p virtax-control --all-targets
    log=$out/tests.log
    # One test founds a new cluster with two of its three nodes. With the patch a new cluster needs all three. So this
    # test fails, and that is one of the limits we name. It is run alone, and has to fail for the page to be true.
    if cargo test --locked -p virtax-cluster --test proposing -- --exact $known; then
        echo "$known passes: the page says it does not" >&2
        exit 1
    fi
    echo "KNOWN, AND NAMED ON THE PAGE: $known fails"
    if cargo test --locked --no-fail-fast -p virtax-cluster -- --skip $known 2>&1 | tee "$log"; then exit; fi
    # A test program that dies names no failed test. Nothing below would see it.
    if grep -E '\(signal: [0-9]' "$log"; then exit 1; fi
    # Some tests wait for a limited time, and a busy runner can be too slow. Each that failed is named, and run once
    # more alone. If more than five failed, or one fails again, all has failed.
    sed -n 's/^test \(.*\) \.\.\. FAILED$/\1/p' "$log" | sort -u >"$out/failed"
    [[ -s $out/failed && $(wc -l <"$out/failed") -le 5 ]] || exit 1
    while read -r one; do
        echo "ONCE MORE, ALONE: $one"
        cargo test --locked -p virtax-cluster -- --exact "$one" </dev/null 2>&1 | tee "$out/again.log"
        grep -q '^test result: ok\. 1 passed' "$out/again.log"
    done <"$out/failed"
    exit
fi
cargo build --locked --release -p virtax-control
mkdir -p "$out/bin"
cp "$CARGO_TARGET_DIR/release/virtax-control" "$out/bin/"
ls -l "$out/bin/virtax-control"
