#!/bin/sh
# Everything that can still matter, as one JSON object. No clocks, no process numbers, no random names.
# Sending again and again would lead to new numbers without end. More than 3 is wrong however many it is.
sent=$(wc -l < /data/sent)
[ "$sent" -gt 3 ] && sent='"more than 3"'
echo "{\"letters_sent\": $sent, \"letters_held_in_memory\": $(cat /run/worker.held)}"
