# One machine with Docker in it, and in that the Linux lab of devops-troubleshooting-labs, unchanged:
# https://github.com/RomanVihovsky/devops-troubleshooting-labs (MIT). Run ./prepare.sh first.
FROM docker.io/library/docker:29.9.2-dind AS docker

FROM docker.io/library/debian:trixie-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends bash ca-certificates git iproute2 iptables jq kmod openssh-client procps python3
# Docker's own programs, as its official image has them. They need no library.
COPY --from=docker /usr/local/bin/ /usr/local/bin/
COPY --from=docker /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/

# Static dockerd passes its 0000 umask to docker exec. Use a server's usual
# 0022 so SSH and cron accept the files the lab writes.
RUN cd /usr/local/bin && mv containerd-shim-runc-v2 /usr/local/libexec/ \
 && printf '#!/bin/sh\numask 022\nexec /usr/local/libexec/containerd-shim-runc-v2 "$@"\n' > containerd-shim-runc-v2 \
 && chmod 755 containerd-shim-runc-v2

# The authors' files at one commit. A commit's name is the checksum of all it holds, and git checks it.
COPY source.env /incident/
RUN . /incident/source.env \
 && git init -q /opt/labs && cd /opt/labs \
 && git fetch -q --depth 1 "$SOURCE" "$COMMIT" && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "$COMMIT"

COPY server.tar /incident/
COPY main.sh state.sh course.py /incident/
RUN chmod 755 /incident/*.sh
CMD ["/incident/main.sh"]
