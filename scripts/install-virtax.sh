#!/usr/bin/env bash
# Install a one-node Virtax cluster on a GitHub-hosted Linux runner.
set -euo pipefail

VERSION=0.1.28
BASE=https://storage.googleapis.com/virtax-releases/releases/$VERSION
INSTALLER=virtax-install-linux-x86_64
WORK=${RUNNER_TEMP:-/tmp}/virtax
mkdir -p "$WORK" && cd "$WORK"

# Whole copies end by themselves on some processors (Virtax issue 3000), so every job names its own.
grep -m1 "model name" /proc/cpuinfo

[ -e /dev/kvm ] || { echo "no /dev/kvm on this machine"; exit 1; }

read -r CARD IP < <(ip -j route get 1.1.1.1 | jq -r '.[0] | "\(.dev) \(.prefsrc)"')

# The installer works over ssh, also on one machine.
install -d -m 700 ~/.ssh
[ -f ~/.ssh/id_ed25519 ] || ssh-keygen -qt ed25519 -N '' -f ~/.ssh/id_ed25519
cat ~/.ssh/id_ed25519.pub >> ~/.ssh/authorized_keys
chmod 600 ~/.ssh/authorized_keys && chmod go-w ~
sudo systemctl start ssh
ssh-keyscan -H "$IP" >> ~/.ssh/known_hosts 2>/dev/null

sudo sysctl -qw net.ipv4.conf.all.rp_filter=2
# Docker's forward policy is DROP.
sudo iptables -I FORWARD -s 10.64.0.0/10 -j ACCEPT
sudo iptables -I FORWARD -d 10.64.0.0/10 -j ACCEPT

for file in SHA256SUMS "$INSTALLER"; do curl -fsSLO --retry 8 --retry-all-errors --retry-delay 3 "$BASE/$file"; done
grep " $INSTALLER\$" SHA256SUMS | sha256sum -c
chmod +x "$INSTALLER"

"./$INSTALLER" init --example single-node
sed -i -E \
  -e "s/^version = .*/version = \"$VERSION\"/" \
  -e "s/^ssh = .*/ssh = \"$USER@$IP\"/" \
  -e "s/^outside = .*/outside = \"$CARD\"/" \
  -e "s/^size = \"64GiB\"/size = \"${POOL_SIZE:-48GiB}\"/" \
  -e "/^#/! s/192\.0\.2\.10/$IP/g" cluster.toml
"./$INSTALLER" up cluster.toml

KEY=$(cat .virtax-state/api-key)
echo "::add-mask::$KEY"
{ echo "VIRTAX_API=$IP"; echo "VIRTAX_API_KEY=$KEY"; } >> "$GITHUB_ENV"
