#!/usr/bin/env bash
# Build the four server programs on Linux x86-64. See v0.1.28 setup and release/build.
# With `test PACKAGE...` run Virtax's own tests of these packages instead, with both patches.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
out=$root/runs/clock
mkdir -p "$out/bin"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
[[ $(uname -sm) == 'Linux x86_64' ]] || { echo "Build on Linux x86-64" >&2; exit 1; }
git clone --depth 1 --branch v0.1.28 https://github.com/boxd-sh/virtax "$work/virtax"
cd "$work/virtax"
commit=$(git rev-parse HEAD)
[[ $commit == bb0563d86d3d49b924a08c09c78677dde611eddb ]] || { echo "Unexpected tag commit $commit"; exit 1; }
git apply --check "$root"/virtax-patch/*.patch
git apply "$root"/virtax-patch/*.patch

# Only the tools these packages need. Use the versions and checksums in setup.
fetch() {
    echo "Fetching $1"
    curl -fsSL --retry 4 --retry-all-errors "$1" -o "$work/$2"
    echo "$3  $work/$2" | sha256sum --check
    tar -xf "$work/$2" -C "$work"
}
fetch https://ziglang.org/download/0.17.1/zig-x86_64-linux-0.17.1.tar.xz zig.tar.xz \
    3581863e3cbcfd0fce0efc682ce7e9e93da96668a977791d356a26d2a7e9b17a
fetch https://github.com/aya-rs/bpf-linker/releases/download/v0.13.0/bpf-linker-x86_64-unknown-linux-musl.tar.zst bpf.tar.zst \
    0e9b2b30f68898177f1cb6f0ecbfa909a82479473a49a0ef66529fd088e3e410
fetch https://go.dev/dl/go1.27.5.linux-amd64.tar.gz go.tar.gz \
    174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91
export PATH="$work/zig-x86_64-linux-0.17.1:$work:$work/go/bin:$PATH"
unset GOROOT RUSTUP_TOOLCHAIN
export CARGO_TARGET_DIR="$out/target"
for folder in . worker/ebpf; do
    channel=$(sed -n 's/^channel = "\(.*\)"/\1/p' "$folder/rust-toolchain.toml")
    components=()
    if [[ $folder == worker/ebpf ]]; then components+=(--component rust-src); fi
    rustup toolchain install "$channel" --profile minimal "${components[@]}"
    (cd "$folder" && rustc -V)
done
zig version
go version
bpf-linker --version
./setup --go-modules
if [[ ${1:-} == test ]]; then
    shift
    cargo fmt --all --check
    # One of the tests asks cargo for the crates of every platform, and may not fetch them itself.
    cargo fetch --locked
    # The compiler overflows its usual stack on some of the tests.
    export RUST_MIN_STACK=67108864 CARGO_PROFILE_TEST_DEBUG=0 CARGO_PROFILE_DEV_DEBUG=0
    # Some of these tests wait for something for a limited time, and a busy runner can be too slow for one of them.
    # So the few that fail are run once more, each alone, and named. If one fails again, all has failed.
    # A program that crashed names no test that failed, so then there is no second try.
    tested() {
        local log=$work/tests.log again=$work/again.log one
        if cargo test --locked --no-fail-fast "$@" 2>&1 | tee "$log"; then return; fi
        if grep -q "process didn't exit successfully.*(signal:" "$log"; then return 1; fi
        sed -n 's/^test \(.*\) \.\.\. FAILED$/\1/p' "$log" | sort -u > "$work/failed"
        [[ -s $work/failed && $(wc -l < "$work/failed") -le 5 ]] || return 1
        while read -r one; do
            echo "ONCE MORE, ALONE: $one"
            cargo test --locked "$@" -- --exact "$one" < /dev/null 2>&1 | tee "$again" || return 1
            grep -q '^test result: ok\. 1 passed' "$again" || return 1
        done < "$work/failed"
    }
    for package in "$@"; do
        if [[ $package == virtax-worker ]]; then
            # Only rustc needs the larger stack. The worker starts many threads and
            # can run out of memory starting e2fsck if each reserves 64 MiB.
            CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_RUNNER='env -u RUST_MIN_STACK' tested --package "$package"
        else
            tested --package "$package"
        fi
        # The tests that load packet programs, and others that need root, as in Virtax's own `check`.
        case $package in
            virtax-network) what=() which=() ;;
            # Two root tests remove large directory trees with a time limit. Run them one at a time.
            virtax-worker) what=(--bin virtax-worker) which=(as_root --test-threads=1) ;;
            *) continue ;;
        esac
        built=$(cargo test --locked --package "$package" "${what[@]}" --no-run --message-format=json)
        for tests in $(sed -n 's/.*"executable":"\([^"]*\)".*/\1/p' <<< "$built"); do
            sudo -n "$tests" --ignored "${which[@]}"
        done
    done
    exit
fi
VIRTAX_RELEASE=0.1.28 VIRTAX_COMMIT="$commit" cargo build --release --locked \
    --package virtax-vmm --package virtax-worker --package virtax-control --package virtax-ingress
install -m 755 "$CARGO_TARGET_DIR"/release/virtax-{worker,vmm,control,ingress} "$out/bin/"
release/license-files "$out/bin"
cd "$out/bin"
sha256sum virtax-worker virtax-vmm virtax-control virtax-ingress | tee SHA256SUMS
