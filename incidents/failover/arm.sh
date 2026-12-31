#!/bin/sh
# On the primary: a firewall rule is rolled out that refuses new connections to the database. Open ones go on.
# On the app: three customers order. The checkout cannot open a new connection, so it keeps them waiting.
set -eu
case "$ROLE" in
    primary)
        mkdir -p /etc/nftables.d
        cat > /etc/nftables.d/shop.nft <<'NFT'
table inet shop {
    chain input {
        type filter hook input priority 0;
        iifname "lo" accept
        tcp dport 5432 tcp flags & (syn | ack) == syn reject with tcp reset
    }
}
NFT
        nft -f /etc/nftables.d/shop.nft
        sync
        ;;
    app)
        until /incident/shop.py state | grep -q '"open": false'; do sleep 0.1; done
        for n in 41 42 43; do echo "customer $n" > "/srv/shop/queue/$n"; done
        sync
        ;;
esac
