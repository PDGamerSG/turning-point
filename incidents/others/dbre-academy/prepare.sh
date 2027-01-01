#!/usr/bin/env bash
# Build the authors' MySQL image with their own script, and put it beside the Dockerfile as mysql.tar.
# It needs the network, and a machine in Virtax has none, so it happens before.
set -euo pipefail
cd "$(dirname "$0")"
source source.env

git init -q .source
git -C .source fetch -q --depth 1 "$SOURCE" "$COMMIT"
git -C .source checkout -q FETCH_HEAD
[ "$(git -C .source rev-parse HEAD)" = "$COMMIT" ]

LAB_DIR=$PWD/.source/labs bash -c '. "$LAB_DIR/scripts/lib.sh"; ensure_image'
docker save dbre-academy/mysql:8.4 -o mysql.tar
cp ../main.sh main.sh
