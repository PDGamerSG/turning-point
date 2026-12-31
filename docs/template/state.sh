#!/bin/sh
# Everything that can still matter, as one JSON object. No clocks, no process numbers, no random names.
echo "{\"letters_sent\": $(wc -l < /data/sent), \"letters_held_in_memory\": $(cat /run/worker.held)}"
