# One machine with Docker in it, and in that the lab of the DBRE Academy, unchanged:
# https://github.com/MoiToiTech/dbre-academy (code: Apache-2.0). Run ./prepare.sh first, it makes mysql.tar.
FROM docker.io/library/docker:29.9.2-dind AS docker

FROM docker.io/library/debian:trixie-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends bash ca-certificates git iproute2 iptables jq kmod procps
# Docker's own programs, as its official image has them. They need no library.
COPY --from=docker /usr/local/bin/ /usr/local/bin/
COPY --from=docker /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/

# The authors' files at one commit. A commit's name is the checksum of all it holds, and git checks it.
COPY source.env /incident/
RUN . /incident/source.env \
 && git init -q /opt/dbre-academy && cd /opt/dbre-academy \
 && git fetch -q --depth 1 "$SOURCE" "$COMMIT" && git checkout -q FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "$COMMIT"

COPY mysql.tar /incident/
COPY main.sh step.sh move.sh state.sh /incident/
RUN chmod 755 /incident/*.sh
WORKDIR /opt/dbre-academy/labs
CMD ["/incident/main.sh"]
