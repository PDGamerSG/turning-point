#!/usr/bin/env bash
# Run stage.sh many times, each run in a container of its own, two at once.
#   runs.sh BUILD CONTROL CLIENT OUT STAGING=RUNS...
# BUILD is released or fence. CONTROL is the folder with virtax-control, CLIENT the one with vx.
# The output of each run goes to OUT/BUILD-STAGING-NUMBER.txt, for judge.py.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
build=$1 control=$(cd "$2" && pwd) client=$(cd "$3" && pwd)
mkdir -p "$4"; out=$(cd "$4" && pwd); shift 4
docker build -q -t virtax-fence-stage -f "$here/Dockerfile" "$here" >/dev/null
one() {
    docker run --rm --name "fence-$1-$2-$3" --cpus 2 -e CONTROL=/control -e CLIENT=/client -e DIES_AT=$((10 + $3 % 3)) \
        -v "$4:/control:ro" -v "$5:/client:ro" -v "$6/stage.sh:/stage.sh:ro" \
        virtax-fence-stage bash /stage.sh "$2" >"$7/$1-$2-$3.txt" 2>&1 || true
    echo "$1 $2 $3: $(tail -1 "$7/$1-$2-$3.txt")"
}
export -f one
for asked in "$@"; do
    for number in $(seq "${asked#*=}"); do
        printf '%s\0' "$build" "${asked%=*}" "$number" "$control" "$client" "$here" "$out"
    done
done | xargs -0 -n 7 -P "${AT_ONCE:-2}" bash -c 'one "$@"' _
