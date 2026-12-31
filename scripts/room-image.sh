#!/usr/bin/env bash
# Build an image and serve it to the workers from a registry on this machine. Nothing is published.
#   room-image.sh [FOLDER]     default: the practice room, rooms/ops
set -euo pipefail
cd "$(dirname "$0")/.."

IP=$(ip -j route get 1.1.1.1 | jq -r '.[0].prefsrc')
FOLDER=${1:-rooms/ops}
TAG=$(basename "$FOLDER"):$(git rev-parse --short HEAD)
SECRET=$(openssl rand -hex 16)
echo "::add-mask::$SECRET"

# Virtax reads from a private address only when it keeps a sign-in for that registry, so ours has one.
AUTH=${RUNNER_TEMP:-/tmp}/registry-auth
mkdir -p "$AUTH"
docker run --rm --entrypoint htpasswd httpd:2-alpine -Bbn room "$SECRET" > "$AUTH/htpasswd"
docker rm -f room-registry > /dev/null 2>&1 || true
docker run -d --name room-registry -p 5000:5000 -v "$AUTH:/auth:ro" \
  -e REGISTRY_AUTH=htpasswd -e REGISTRY_AUTH_HTPASSWD_REALM=room \
  -e REGISTRY_AUTH_HTPASSWD_PATH=/auth/htpasswd registry:2 > /dev/null
for _ in $(seq 50); do curl -s -o /dev/null "http://127.0.0.1:5000/v2/" && break; sleep 0.2; done

docker build -q -t "127.0.0.1:5000/$TAG" "$FOLDER"
echo "$SECRET" | docker login 127.0.0.1:5000 -u room --password-stdin > /dev/null 2>&1
docker push -q "127.0.0.1:5000/$TAG"

{ echo "ROOM_IMAGE=$IP:5000/$TAG"; echo "ROOM_USER=room"; echo "ROOM_TOKEN=$SECRET"; } >> "$GITHUB_ENV"
