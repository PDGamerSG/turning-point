# The official PostgreSQL image, unchanged, for all three machines. ROLE says which one a machine is.
# iproute2 is for Turning Point: it joins the machines of a copy by an overlay network. nftables is the firewall
# of this incident.
FROM docker.io/library/postgres:17-trixie
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends iproute2 nftables procps python3 python3-psycopg2 > /dev/null \
    && rm -rf /var/lib/apt/lists/*
ENV POSTGRES_HOST_AUTH_METHOD=trust
COPY schema.sql /docker-entrypoint-initdb.d/shop.sql
COPY main.sh primary.sh standby.sh ready.sh arm.sh shop.py state.sh solved.sh /incident/
RUN chmod 755 /incident/*.sh /incident/shop.py && mkdir -p /srv/shop/queue /srv/shop/taken
CMD ["/incident/main.sh"]
