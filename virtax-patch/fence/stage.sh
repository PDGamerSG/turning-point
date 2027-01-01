#!/bin/bash
# One run of the staging in PREDICTION.md, inside a container of its own.
#   stage.sh lost     a power cut, and one node comes back without its disk (points 1 and 2)
#   stage.sh kept     the same power cut, and every disk is kept
#   stage.sh new      a new cluster, one node started after the other (point 3)
#   stage.sh old      an old leader, cut off while a newer one leads, meets the emptied node (added after the attack)
#   stage.sh floor    as old, but the emptied node hears of the newer leader first, and then meets the old one alone
#   stage.sh again    as lost, and the emptied node is killed twice while it waits (point 4)
# It needs virtax-control and vx in the folders CONTROL and CLIENT name.
# It prints facts, one on a line, and last "RESULT name=value ...".
set -u
what=$1
control=${CONTROL:-/w/bin}/virtax-control
export PATH=$PATH:${CLIENT:-/w}
W=$(mktemp -d); cd "$W" || exit 2

openssl rand -hex 32 >kek; openssl rand -hex 32 >nk
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 30 -subj "/CN=try" \
    -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -keyout k.pem -out ca.pem 2>/dev/null
for n in 1 2 3; do cat >$n.toml <<C
[common]
controls = [{ name = "ctl-1", at = "127.0.0.11" }, { name = "ctl-2", at = "127.0.0.12" }, { name = "ctl-3", at = "127.0.0.13" }]
kek = "$(cat kek)"
node_key = "$(cat nk)"
ranges = []
name_servers = ["1.1.1.1"]
default_issuer = "try"
[[common.issuers]]
kind = "ca"
name = "try"
certificate = '''$(cat ca.pem)'''
key = '''$(cat k.pem)'''
[own]
name = "ctl-$n"
at = "127.0.0.1$n"
listen = "127.0.0.1$n"
keep = "$W/keep-$n"
C
done

# Time since the host started, in ms. The wall clock can jump, this one cannot.
now() { awk '{printf "%d", $1 * 1000}' /proc/uptime; }
since() { echo $(($(now) - $1)); }
up() { VIRTAX_LOG=info setsid "$control" --config $1.toml >>$1.log 2>&1 </dev/null & echo $! >$1.pid; }
down() { kill -9 "$(cat $1.pid)"; while kill -0 "$(cat $1.pid)" 2>/dev/null; do sleep 0.02; done; } 2>/dev/null
ask() { VIRTAX_API=127.0.0.1$1 timeout "${T:-5}" vx "${@:2}" 2>&1; }
port() { until (exec 3<>/dev/tcp/127.0.0.1$1/"${API_PORT:-7400}") 2>/dev/null; do sleep 0.05; done; }
leader() { ask "$1" cluster leader | grep -oE 'ctl-[123]' | head -1; }
# The networks node $1 knows, as a sorted list. Fails when the node cannot be asked.
names() { ask "$1" network list >raw-$1 || return 1; grep -oE '\b[nmk][0-9]+\b' raw-$1 | sort -u; }
# Waits at most $2 ms until a change through node $1 is confirmed, and prints how long it took.
confirmed() {
    local from i=0; from=$(now)
    while [ "$(since "$from")" -lt "$2" ]; do
        i=$((i + 1))
        if T=3 ask "$1" network create --name "$3$i" >/dev/null; then echo "$3$i" >>acked; since "$from"; return; fi
        sleep 0.1
    done
    echo never
}
# Waits at most $1 ms until the three nodes list the same networks, all of the noted ones among them.
agree() {
    local from; from=$(now)
    while [ "$(since "$from")" -lt "$1" ]; do
        if names 1 >h1 && names 2 >h2 && names 3 >h3 && cmp -s h1 h2 && cmp -s h2 h3 \
            && [ -z "$(sort -u acked | comm -23 - h1)" ]; then since "$from"; return; fi
        sleep 0.2
    done
    echo never
}
key() {
    for _ in $(seq 60); do "$control" --config 1.toml key --name t >key 2>key.err && [ -s key ] && break; sleep 0.5; done
    VIRTAX_API_KEY=$(tail -1 key | awk '{print $NF}'); export VIRTAX_API_KEY
}

: >acked
for n in 1 2 3; do up $n; port $n; echo "node $n answers on its port"; done
began=$(now)
key
first=$(confirmed 1 30000 m)
echo "first change confirmed after $(since "$began") ms"
if [ "$what" = new ]; then
    took=$([ "$first" = never ] && echo never || since "$began")
    echo "RESULT what=new first_ms=$took agree_ms=$(agree 30000)"
    exit
fi
[ "$first" = never ] && { echo "RESULT what=$what broken=no-first-leader"; exit 1; }

for _ in $(seq 50); do L=$(leader 1); L=${L#ctl-}; [ -n "$L" ] && break; sleep 0.1; done
[ -n "$L" ] || { echo "RESULT what=$what broken=no-leader-named"; exit 1; }
V=$((L % 3 + 1)); O=$((V % 3 + 1))
echo "ctl-$L leads, ctl-$V loses its disk, ctl-$O is the third"
if [ "$what" = old ] || [ "$what" = floor ]; then
    kill -STOP "$(cat $L.pid)"
    newer=$(confirmed $O 15000 n)
    echo "ctl-$L is held still; a change through ctl-$O confirmed after $newer ms"
    [ "$newer" = never ] && { echo "RESULT what=$what broken=no-newer-leader"; exit 1; }
    N=$(leader $O); N=${N#ctl-}
    # The newer leader keeps its disk. The other one of the two loses it.
    if [ "$N" = "$V" ]; then V=$O; O=$N; fi
    down $V; kill -STOP "$(cat $O.pid)"; rm -rf "keep-$V"; : >$V.log
    kill -CONT "$(cat $L.pid)"; up $V; port $V
    if [ "$what" = floor ]; then
        sleep 1; kill -STOP "$(cat $L.pid)"; kill -CONT "$(cat $O.pid)"
        for _ in $(seq 1000); do grep -q 'this node follows' $V.log && break; sleep 0.005; done
        kill -STOP "$(cat $O.pid)"; kill -CONT "$(cat $L.pid)"
    fi
    follows=$(grep -c 'this node follows' $V.log)
    alone=$(confirmed $L 10000 k)
    echo "ctl-$O leads and is held still, ctl-$V is emptied; a change through the old leader ctl-$L confirmed: $alone"
    # A node that has caught up may win a new election with the old leader's vote. That is as it should be.
    by=none; [ "$alone" = never ] || { by=$(leader $L); [ "$by" = "ctl-$V" ] && by=emptied; [ "$by" = "ctl-$L" ] && by=old; }
    echo "log: $(sed 's/\x1b\[[0-9;]*m//g' $V.log | grep -c 'is lifted') times lifted"
    kill -CONT "$(cat $O.pid)"
    same=$(agree 30000); most=0
    for n in 1 2 3; do names $n >have-$n || echo "ctl-$n could not be asked"
        lacks=$(sort -u acked | comm -23 - have-$n | wc -l); [ "$lacks" -gt "$most" ] && most=$lacks; done
    echo "RESULT what=$what newer_leader_ms=$newer followed=$follows led_by=${by:-unknown} lost=$most old_leader_ms=$alone agree_ms=$same"
    exit
fi
( i=0; while :; do i=$((i + 1)); ask $L network create --name "n$i" >/dev/null && echo "n$i" >>acked; done ) & load=$!
sleep 2
kill -STOP "$(cat $O.pid)"; held=$(wc -l <acked); sleep 0.4
held=$(($(wc -l <acked) - held))
kill -9 "$(cat 1.pid)" "$(cat 2.pid)" "$(cat 3.pid)"; kill $load; wait 2>/dev/null
noted=$(wc -l <acked); echo "confirmed before the power cut: $noted"
before=$(wc -l <$V.log)
[ "$what" = kept ] || rm -rf "keep-$V"
up $V; up $O
if [ "$what" = again ]; then
    port $V; sleep 2; down $V; up $V; port $V; sleep 4
else
    sleep 8
fi
early=$(leader $O); early=${early:-none}
up $L; back=$(now)
if [ "$what" = again ]; then port $L; sleep 0.3; down $V; up $V; port $V; fi
same=$(agree 30000)
echo "all three hold the same after $same ms of asking, $(since "$back") ms after ctl-$L started"
most=0; silent=0
for n in $L $V $O; do
    if names $n >have-$n; then
        sort -u acked | comm -23 - have-$n >lacks-$n
        lacks=$(wc -l <lacks-$n); [ "$lacks" -gt "$most" ] && most=$lacks
        echo "ctl-$n lacks $lacks confirmed: $(tr '\n' ' ' <lacks-$n)"
    else silent=$((silent + 1)); echo "ctl-$n could not be asked"; fi
done
after=skipped
if [ "$same" != never ]; then
    # The emptied node has to vote now: the leader goes, and only it and one other are left.
    sleep 2; N=; for _ in $(seq 20); do N=$(leader $V); N=${N#ctl-}; [ -n "$N" ] && break; sleep 0.2; done
    [ -n "$N" ] || { echo "RESULT what=$what broken=no-leader-to-kill"; exit 1; }
    if [ "$N" = "$V" ]; then gone=$O; else gone=$N; fi
    echo "ctl-$N leads; ctl-$gone is killed"; down "$gone"
    after=$(confirmed $V 30000 k)
    echo "a change through ctl-$V confirmed after $after ms"
fi
# What the emptied node said of its fence since the cut. The released build has none and says nothing.
tail -n +$((before + 1)) $V.log | sed 's/\x1b\[[0-9;]*m//g' | grep fence >said
sed 's/^/log: /' said | cut -c1-400 | head -20
behind=$(grep -c 'starts behind its fence' said)
echo "RESULT what=$what confirmed=$noted while_held=$held lost=$most silent=$silent fenced_starts=$behind leader_before_last=$early agree_ms=$same after_ms=$after"
