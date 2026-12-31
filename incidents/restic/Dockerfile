# restic and rest-server in the versions of the report, unchanged. The restic image of that version is for amd64
# only, so we take the program from the official release, with its published checksum. We add files and three days.
FROM docker.io/library/alpine:3.22
COPY --from=docker.io/restic/rest-server:0.12.0 /usr/bin/rest-server /usr/bin/rest-server
RUN set -e; case $(uname -m) in \
        x86_64) arch=amd64 sum=44ce3367b0b413ad48757de8e2a1f4e2c30137e7cdc77db64906f3eb7087b78f ;; \
        aarch64) arch=arm64 sum=1f9d03503d8756311b7904e99aee3460f1ace427aad88f6dcba6a97a9c5a8171 ;; \
    esac; \
    wget -qO /tmp/restic.bz2 \
        https://github.com/restic/restic/releases/download/v0.15.2/restic_0.15.2_linux_$arch.bz2; \
    echo "$sum  /tmp/restic.bz2" | sha256sum -c; \
    bunzip2 -c /tmp/restic.bz2 > /usr/bin/restic; chmod 755 /usr/bin/restic; rm /tmp/restic.bz2
COPY *.sh /incident/
RUN chmod 755 /incident/*.sh && /incident/days.sh
CMD ["/incident/main.sh"]
