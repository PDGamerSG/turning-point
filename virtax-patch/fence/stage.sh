#!/bin/bash
# One run of the staging in PREDICTION.md, inside a container of its own.
#   stage.sh lost     a power cut, and one node comes back without its disk (points 1 and 2)
#   stage.sh kept     the same power cut, and every disk is kept
#   stage.sh new      a new cluster, one node started after the other (point 3)
#   stage.sh old      an old leader, cut off while a newer one leads, meets the emptied node (added after the attack)
#   stage.sh floor    as old, but the emptied node hears of the newer leader first, and then meets the old one alone
#   stage.sh again    as lost, and the emptied node is killed twice while it waits (point 4)
#   stage.sh partly   as lost, but the released build runs on the emptied folder first, and dies with a part of the log
#   stage.sh snap     as lost, but the two others compacted their logs, so the emptied node gets a snapshot
#   stage.sh upgrade  a cluster on the released build gets the other one node by node, under load
#   stage.sh lease    a power cut in the middle of an upgrade: the released build runs alone on the emptied folder, and
#                     raises its vote; the old leader leads again, and has to take that vote
#   stage.sh once     the same after a power cut, all three at once, and no disk is lost
#   stage.sh unready  the first node of a new cluster to take part dies at once, and comes back empty
#   stage.sh late     one node never caught up, another loses its disk: both wait, until the released build helps
#   stage.sh mixed    each node of a new cluster ran the released build first; the first leader dies for good at once
#   stage.sh copy     as lost, but an older copy of the folder is put back, which is the other thing the manual forbids
# It needs virtax-control and vx in the folders CONTROL and CLIENT name.
# It prints facts, one on a line, and last "RESULT name=value ...".
set -u
what=$1
control=${CONTROL:-/w/bin}/virtax-control
new=$control released=${CLIENT:-/w}/bin/virtax-control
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
all() { for n in 1 2 3; do "$1" $n; done; }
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
# Makes a key at node $2, which works only while a node leads. Tries $1 times.
key() {
    for _ in $(seq "${1:-60}"); do timeout 4 "$control" --config "${2:-1}.toml" key --name t >key 2>key.err && [ -s key ] && break; sleep 0.5; done
    VIRTAX_API_KEY=$(tail -1 key 2>/dev/null | awk '{print $NF}'); export VIRTAX_API_KEY
    [ -s key ]
}

: >acked
if [ "$what" = unready ]; then
    all up
    for _ in $(seq 4000); do X=$(grep -l 'is lifted' *.log | head -1); [ -n "$X" ] && break; done; X=${X%.log}
    [ -n "$X" ] || { echo "RESULT what=unready broken=no-fence"; exit 1; }
    down "$X"; sleep 10
    two=no; for n in 1 2 3; do [ $n != "$X" ] && key 3 $n && two=yes; done; rm -f key
    echo "ctl-$X took part first and died; a leader among the two others 10 s later: $two"
    rm -rf "keep-$X"; : >"$X.log"; up "$X"; back=$(now); key
    echo "RESULT what=unready two_alone=$two first_ms=$([ "$(confirmed 1 30000 m)" = never ] && echo never || since "$back") agree_ms=$(agree 30000)"
    exit
fi
if [ "$what" = mixed ]; then
    control=$released; for n in 1 2 3; do up $n; port $n; sleep 0.3; down $n; : >$n.log; done
    control=$new; all up
    for _ in $(seq 8000); do X=$(grep -lE 'establish_leader|become leader' *.log | head -1); [ -n "$X" ] && break; done; X=${X%.log}
    [ -n "$X" ] || { echo "RESULT what=mixed broken=no-first-leader"; exit 1; }
    down "$X"; gone=$(now); A=$((X % 3 + 1)); B=$((A % 3 + 1))
    for _ in $(seq 10); do key 1 $A || key 1 $B; [ -s key ] && break; done
    took=$(confirmed $A 10000 m)
    # Both hold the same log: what one of them confirmed, the other has too.
    same=never; for _ in $(seq 50); do names $A >h1 && names $B >h2 && [ -s h1 ] && cmp -s h1 h2 && { same=yes; break; }; sleep 0.2; done
    echo "the first leader ctl-$X died at once and for good"
    echo "RESULT what=mixed first_ms=$([ "$took" = never ] && echo never || since "$gone") same=$same"
    exit
fi
if [ "$what" = late ]; then
    control=$released; up 3; port 3; sleep 2; down 3; up 1; up 2; port 1; port 2; key
    for i in $(seq 40); do ask 1 network create --name "n$i" >/dev/null && echo "n$i" >>acked; done
    L=$(leader 1); L=${L#ctl-}; [ -n "$L" ] || { echo "RESULT what=late broken=no-leader-named"; exit 1; }
    V=$((3 - L)); down 1; down 2; rm -rf "keep-$V"
    control=$new; all up; all port; first=$(confirmed $L 15000 m)
    echo "ctl-3 never caught up, ctl-$V is emptied; a change within 15 s: $first"
    all down; control=$released; up $L; up 3; port $L; port 3; helped=$(confirmed $L 20000 k)
    for _ in $(seq 100); do names $L >h1 && names 3 >h3 && cmp -s h1 h3 && break; sleep 0.2; done
    down $L; down 3; rm -rf "keep-$V"; control=$new; all up; all port; back=$(now)
    same=$(agree 30000); most=0
    for n in 1 2 3; do names $n >have-$n || echo "ctl-$n could not be asked"
        lacks=$(sort -u acked | comm -23 - have-$n | wc -l); [ "$lacks" -gt "$most" ] && most=$lacks; done
    echo "RESULT what=late confirmed=$(wc -l <acked) waited=$([ "$first" = never ] && echo yes || echo no) released_ms=$helped lost=$most agree_ms=$same after_ms=$(confirmed $V 30000 m) all_ms=$(since "$back")"
    exit
fi
if [ "$what" = upgrade ] || [ "$what" = once ] || [ "$what" = lease ]; then control=$released; fi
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
if [ "$what" = upgrade ]; then
    for n in 1 2 3; do
        ( i=0; while :; do i=$((i + 1)); T=2 ask $n network create --name "n$n$i" >/dev/null && echo "$(now) n$n$i" >>times; done ) & echo $! >>loads
    done
    sleep 3; control=$new
    for n in 1 2 3; do down $n; up $n; port $n; echo "ctl-$n runs the other build"; sleep 4; done
    kill $(cat loads); wait $(cat loads) 2>/dev/null; cut -d' ' -f2 times >>acked
    # The end of the load counts as one more change. So a cluster that stops for good has a long gap too.
    gap=$({ cat times; now; echo; } | sort -n | awk 'NR > 1 && $1 - before > most { most = $1 - before } { before = $1 } END { print most + 0 }')
    same=$(agree 30000); most=0
    for n in 1 2 3; do names $n >have-$n || echo "ctl-$n could not be asked"
        lacks=$(sort -u acked | comm -23 - have-$n | wc -l); [ "$lacks" -gt "$most" ] && most=$lacks; done
    # Each node answers a list from its own copy, also when nobody leads. So each has to take one more change.
    through=0; slowest=0
    for n in 1 2 3; do
        took=$(confirmed $n 10000 "k$n"); echo "one more change through ctl-$n: $took ms"
        [ "$took" = never ] && continue
        through=$((through + 1)); [ "$took" -gt "$slowest" ] && slowest=$took
    done
    for n in 1 2 3; do sed 's/\x1b\[[0-9;]*m//g' $n.log | grep -E 'fence' | cut -c1-200 | sed "s/^/ctl-$n: /"; done
    echo "RESULT what=upgrade confirmed=$(wc -l <times) longest_gap_ms=$gap lost=$most agree_ms=$same through=$through after_ms=$slowest unsure=$(cat *.log | grep -c 'Unsure')"
    exit
fi
if [ "$what" = lease ]; then
    # The term of the vote that node $1 found on its disk at its last start.
    term() { sed 's/\x1b\[[0-9;]*m//g' $1.log | grep -oE 'get_initial_state: vote: <T[0-9]+' | tail -1 | grep -oE '[0-9]+$'; }
    for i in $(seq 20); do ask $L network create --name "n$i" >/dev/null && echo "n$i" >>acked; done
    control=$new; down $O; up $O; port $O; sleep 4; echo "ctl-$O has the other build, and ctl-$(leader $O | tail -c 2) leads"
    all down; rm -rf "keep-$V"; : >$V.log
    control=$released; up $V; sleep 15; down $V; control=$new
    up $O; port $O; up $L; port $L; alone=$(confirmed $L 20000 m9); sleep 2
    led=no; [ "$(leader $L)" = "ctl-$L" ] && led=yes
    up $V; port $V; back=$(now)
    echo "ctl-$L leads again: $led, a change without ctl-$V after $alone ms; it found a vote of term $(term $L), ctl-$V one of term $(term $V)"
    same=$(agree 30000); all_ms=$(since "$back"); most=0
    for n in 1 2 3; do names $n >have-$n || echo "ctl-$n could not be asked"
        lacks=$(sort -u acked | comm -23 - have-$n | tee lacks | wc -l); [ "$lacks" -gt "$most" ] && most=$lacks; echo "ctl-$n lacks: $(xargs <lacks)"; done
    after=skipped; [ "$same" = never ] || { down $L; after=$(confirmed $V 30000 k); }
    for n in $L $V $O; do sed 's/\x1b\[[0-9;]*m//g' $n.log | grep fence | cut -c29-240 | uniq -c | tail -4 | sed "s/^/ctl-$n: /"; done
    echo "RESULT what=lease confirmed=$(wc -l <acked) led=$led leader_term=$(term $L) emptied_term=$(term $V) lost=$most agree_ms=$same all_ms=$all_ms after_ms=$after"
    exit
fi
if [ "$what" = copy ]; then
    down $V; cp -a "keep-$V" older; up $V; port $V; for _ in $(seq 100); do [ -n "$(leader $V)" ] && break; sleep 0.1; done
fi
( i=0; while :; do i=$((i + 1)); ask $L network create --name "n$i" >/dev/null && echo "n$i" >>acked; done ) & load=$!
sleep 2
# The leader sends 64 entries at a time. A part is only a part when there are more.
[ "$what" = partly ] && for _ in $(seq 200); do [ "$(wc -l <acked)" -ge 200 ] && break; sleep 0.1; done
compacted=0
[ "$what" = snap ] && for n in $L $O; do "$control" --config $n.toml compact && compacted=$((compacted + 1)); done
kill -STOP "$(cat $O.pid)"; held=$(wc -l <acked); sleep 0.4
held=$(($(wc -l <acked) - held))
kill -9 "$(cat 1.pid)" "$(cat 2.pid)" "$(cat 3.pid)"; kill $load; wait 2>/dev/null
noted=$(wc -l <acked); echo "confirmed before the power cut: $noted"
[ "$what" = kept ] || [ "$what" = once ] || rm -rf "keep-$V"
[ "$what" = once ] && control=$new
[ "$what" = copy ] && mv older "keep-$V"
if [ "$what" = partly ]; then
    # The released build fills the emptied folder from L, and dies with a part. L's log is whole.
    control=$released; up $L; port $L; control=$new
    LD_PRELOAD=/dies.so DIES_AT=${DIES_AT:-7} VIRTAX_LOG=info setsid "$released" --config $V.toml >>$V.log 2>&1 </dev/null & echo $! >$V.pid
    died=no; for _ in $(seq 100); do kill -0 "$(cat $V.pid)" 2>/dev/null || { died=yes; break; }; sleep 0.1; done
    echo "the released build died on ctl-$V: $died"; down $V; down $L
fi
before=$(wc -l <$V.log)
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
if [ "$what" = partly ]; then
    # How much of the log V held when it started again, and how much L did.
    held_by() { sed 's/\x1b\[[0-9;]*m//g' "$1" | grep -o 'get_initial_state: .*last_log_id: T[0-9]*-N[0-9]*\.[0-9]*' | sed -n "$2" | grep -oE 'last_log_id: T[0-9]+-N[0-9]+\.[0-9]+' | grep -oE '[0-9]+$'; }
    part="part=$(tail -n +$((before + 1)) $V.log >after; held_by after 1p) whole=$(held_by $L.log '$p') died=$died "
fi
if [ "$what" = snap ]; then
    got=$(tail -n +$((before + 1)) $V.log | sed 's/\x1b\[[0-9;]*m//g' | grep -ciE 'install.*snapshot|snapshot.*install')
    part="compacted=$compacted snapshot_lines=$got "
fi
echo "RESULT what=$what ${part:-}confirmed=$noted while_held=$held lost=$most silent=$silent fenced_starts=$behind leader_before_last=$early agree_ms=$same after_ms=$after"
