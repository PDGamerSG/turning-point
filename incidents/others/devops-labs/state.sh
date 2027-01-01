#!/bin/bash
# What can still matter, as JSON. When the server is stopped nothing else is left: /data is in its memory.
set -euo pipefail
shopt -s inherit_errexit
docker info > /dev/null 2>&1  # without Docker everything would look stopped

if [ "$(docker inspect -f '{{.State.Running}}' lnx-srv)" != true ]; then
    echo '{"server_runs": false}'
    exit
fi
# The process that the authors' setup wrote down. Its memory holds the messages.
before=$(cat /opt/labs/linux-lab/.state/scenario.pid)
docker exec -i lnx-srv bash -s "$before" <<'S' | jq -cS .
# A server that is just starting goes on by itself, so wait for it, as the authors' own wait_boot does.
for _ in $(seq 90); do
    case $(systemctl is-system-running 2> /dev/null) in running | degraded) break ;; esac
    sleep 1
done
pid=$(systemctl show -p MainPID --value queue-worker)
yes() { if "$@"; then echo true; else echo false; fi; }
holds_deleted() { readlink "/proc/$pid"/fd/* | grep -qx '/data/queue.journal (deleted)'; }
cat <<J
{"server_runs": true,
 "worker_runs": $(yes systemctl is-active --quiet queue-worker),
 "worker_is_the_same_process": $(yes test "$pid" = "$1"),
 "worker_holds_the_deleted_journal": $(yes holds_deleted),
 "journal_has_a_name": $(yes test -e /data/queue.journal),
 "upload_is_there": $(yes test -e /data/uploads/batch-0412.bin),
 "megabytes_used": $(df --output=used -BM /data | tail -1 | tr -dc 0-9)}
J
S
