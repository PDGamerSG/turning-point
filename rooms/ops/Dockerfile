# The practice room: one small machine with Postgres, a few services and an operator called "ops".
FROM debian:trixie-slim

RUN set -eu; \
    apt-get update; \
    apt-get install -y --no-install-recommends postgresql-common; \
    sed -i 's/^#\?create_main_cluster.*/create_main_cluster = false/' /etc/postgresql-common/createcluster.conf; \
    apt-get install -y --no-install-recommends \
        postgresql-17 python3 python3-psycopg2 curl ca-certificates procps nano; \
    # Only Postgres's query compiler and Debian's Perl wrappers need these, and we use neither.
    dpkg --purge --force-depends $(dpkg-query -W -f '${Package}\n' 'libllvm*' 'libz3-4' 'perl' 'perl-modules-*' 'libperl5*'); \
    rm -rf /usr/lib/postgresql/17/lib/bitcode /usr/lib/postgresql/17/lib/llvmjit* \
        /var/lib/apt/lists/* /var/cache/* /var/log/* /usr/share/doc /usr/share/man /usr/share/locale; \
    # Nobody in this room can become another user.
    find / -xdev -perm /6000 -type f -exec chmod a-s {} +

COPY opsroom /usr/lib/python3/dist-packages/opsroom
COPY build.sh start.sh /opt/
RUN sh /opt/build.sh && rm /opt/build.sh

WORKDIR /
CMD ["/bin/sh", "/opt/start.sh"]
