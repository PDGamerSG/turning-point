#!/bin/bash
# Run one numbered step of the authors' solve.sh for 10-final-incident: their lines, cut out of their file.
#   step.sh 1|2|3                 the step
#   step.sh 3 with-its-own-gtid   the step without its line "SET SESSION sql_log_bin = 0;"
export LAB_DIR=/opt/dbre-academy/labs
solve=$LAB_DIR/scenarios/10-final-incident/solve.sh
part=/run/step-$1$2.sh
{
    sed '/^info "1\./,$d' "$solve"  # what stands before the first step: it loads their helpers
    awk -v step="$1." '/^info "/ { on = index($0, "info \"" step) == 1 } on' "$solve"
} > "$part"
[ "$2" != with-its-own-gtid ] || sed -i '/^SET SESSION sql_log_bin = 0;$/d' "$part"
bash "$part"
