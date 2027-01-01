#!/usr/bin/env bash
# Build the authors' server image with their own script, and put it beside the Dockerfile as server.tar.
# It needs the network, and a machine in Virtax has none, so it happens before.
set -euo pipefail
cd "$(dirname "$0")"
source source.env

git init -q .source
git -C .source fetch -q --depth 1 "$SOURCE" "$COMMIT"
git -C .source checkout -q FETCH_HEAD
[ "$(git -C .source rev-parse HEAD)" = "$COMMIT" ]

.source/linux-lab/lab build
docker save linuxlab/server:1 -o server.tar
cp ../main.sh main.sh
