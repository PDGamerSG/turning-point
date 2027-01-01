#!/usr/bin/env bash
# Run the walks and every planted mistake, and say whether each came out as it must.
#   all.sh FOLDER           FOLDER/walk is the program walk.sh built. Each output goes to FOLDER/NAME.txt.
# Then long runs by chance, with more mishaps than a full walk can bear: three lost disks, one after the other, starts
# of the released build in between, a part of the log on a lost disk, and calls that fail.
# A full walk must see every state within its limits, lose nothing and never stop. The walk of an upgrade is cut short.
# A planted mistake must be found.
set -uo pipefail
cd "$1" || exit 2
bad=0
# walk NAME MUST SETTING...: runs one walk. MUST is a pattern its output has to have.
walk() {
    local name=$1 must=$2 line; shift 2
    env "$@" ./walk one_walk --ignored --nocapture 2>&1 | grep -v '^running\|^test \|^$\|^note' | cut -c1-900 >"$name.txt"
    line=$(grep -m1 'Limits {' "$name.txt" | sed 's/.*}: //'); found=$(grep -m1 -oE '^(LOST|STUCK)|nothing confirmed was lost' "$name.txt")
    if grep -qE "$must" "$name.txt"; then said=as-it-must; else said=WRONG; bad=1; fi
    printf '| %s | %s | %s | %s |\n' "$name" "${found:-no answer}" "${line:-no answer}" "$said"
}
# chance NAME MUST SEED SETTING...: many long runs by chance, for SECONDS_EACH seconds.
chance() {
    local name=$1 must=$2 seed=$3; shift 3
    env MODEL_SEED=$seed MODEL_SECONDS=${SECONDS_EACH:-60} MODEL_LONG=150 MODEL_PART=1 MODEL_BACKS=1 MODEL_TERMS=6 \
        MODEL_WRITES=3 MODEL_CRASHES=4 MODEL_DROPS=2 MODEL_LOSSES=3 "$@" ./walk random_walk --ignored --nocapture 2>&1 |
        grep -v '^running\|^test \|^$\|^note\|^round\|^  ' | cut -c1-900 >"$name.txt"
    line=$(grep -m1 -oE '[0-9]+ runs, .* stuck|^run [0-9]+' "$name.txt"); found=$(grep -m1 -oE 'LOST|nothing confirmed was lost' "$name.txt")
    if grep -qE "$must" "$name.txt"; then said=as-it-must; else said=WRONG; bad=1; fi
    printf '| %s | %s | %s | %s |\n' "$name" "${found:-no answer}" "${line:-no answer}" "$said"
}
formed=(MODEL_TERMS=2 MODEL_WRITES=1)
# The released build runs, one node may lose its disk and get a part of the log back, and each gets the fence once.
upgrade=(MODEL_UPGRADE=1 MODEL_PART=1 MODEL_TERMS=2 MODEL_CRASHES=0)
new=(MODEL_NEW=1 MODEL_TERMS=1 MODEL_WRITES=0)
whole='every one within the limits'
echo '| Walk or planted mistake | Found | States | |'; echo '|---|---|---|---|'
if [[ -z ${ONLY:-} || $ONLY == walks ]]; then
    walk running-cluster "$whole" "${formed[@]}" MODEL_SETTLE=${SETTLE:-50}
    # Too many states for a free runner. It stops after 50 minutes and says "cut short".
    walk upgrade '^nothing confirmed was lost' "${upgrade[@]}" MODEL_WRITES=0 MODEL_SETTLE=500 MODEL_SECONDS=3000 MODEL_MOST=200000000
    walk new-cluster "$whole" "${new[@]}" MODEL_SETTLE=${SETTLE:-50}
    walk new-cluster-own-first "$whole" "${new[@]}" MODEL_OWN=1 MODEL_SETTLE=${SETTLE:-50}
    # The released build founds the cluster, and a node loses its disk before there is a leader. Cut short too. It asks
    # only whether a change is lost. Such a cluster can stop, when its first leader dies for good. The page names that.
    walk new-cluster-upgrade '^nothing confirmed was lost' "${new[@]}" MODEL_UPGRADE=1 MODEL_WRITES=1 MODEL_CRASHES=0 MODEL_SETTLE=0 MODEL_SECONDS=1200 MODEL_MOST=200000000
fi
if [[ -z ${ONLY:-} || $ONLY == chance ]]; then
    for seed in 1 2 3 4; do
        chance chance-running-$seed ' 0 stuck; nothing confirmed was lost' $seed
        chance chance-upgrade-$seed ' 0 stuck; nothing confirmed was lost' $seed MODEL_UPGRADE=1
    done
    for seed in 5 6; do
        # Here a stop is no mistake: the page names both as limits. Two lost disks can stop a new cluster for good. And
        # two nodes that never got an entry of a leader wait for ever, also with no disk lost. That happens often here.
        chance chance-new-$seed 'nothing confirmed was lost' $seed MODEL_NEW=1 MODEL_LOSSES=2
        chance chance-new-upgrade-$seed 'nothing confirmed was lost' $seed MODEL_NEW=1 MODEL_UPGRADE=1 MODEL_LOSSES=2
    done
fi
[[ ${ONLY:-mistakes} == mistakes ]] || exit $bad
# Three orders written by hand. Each goes wrong with the mistake planted, ReadyForgetsTheFloor twice and AsksOnce, and
# comes out right without it. The walks do not find these two mistakes.
./walk fence_model --nocapture >orders.txt 2>&1
found=$(grep -oE '(LOST|STUCK):' orders.txt | tr -d : | sort | uniq -c | xargs)
if grep -q '^test result: ok\.' orders.txt && [[ $found == '2 LOST 1 STUCK' ]]; then said=as-it-must; else said=WRONG; bad=1; fi
printf '| ReadyForgetsTheFloor, AsksOnce | %s | three orders written by hand | %s |\n' "$found" "$said"
for mistake in NoFence HearsWhileAsking ForgetsTheFloor VotesWhileFollowing AsksOnlyOne LeastNotMost; do
    walk $mistake '^LOST' "${formed[@]}" MODEL_MISTAKE=$mistake MODEL_DEEP=14 MODEL_SETTLE=0
done
walk MarkNotKept '^LOST' "${formed[@]}" MODEL_CRASHES=2 MODEL_MISTAKE=MarkNotKept MODEL_DEEP=14 MODEL_SETTLE=0
for mistake in TrustsItsLog TrustsItsVote; do
    walk $mistake '^LOST' "${upgrade[@]}" MODEL_WRITES=1 MODEL_MISTAKE=$mistake MODEL_DEEP=14 MODEL_SETTLE=0
done
chance AskingTrustsItsLog 'LOST' 1 MODEL_UPGRADE=1 MODEL_SETTLE=0 MODEL_MISTAKE=AskingTrustsItsLog
walk MarkBeforeFloor '^LOST' "${formed[@]}" MODEL_CRASHES=2 MODEL_MISTAKE=MarkBeforeFloor MODEL_DEEP=16 MODEL_SETTLE=0
walk KeepsItsFirst '^STUCK' "${new[@]}" MODEL_OWN=1 MODEL_MISTAKE=KeepsItsFirst MODEL_SETTLE=1
for mistake in FoundsUnready NoFirstEntry; do
    walk $mistake '^STUCK' "${new[@]}" MODEL_MISTAKE=$mistake MODEL_SETTLE=1
done
exit $bad
