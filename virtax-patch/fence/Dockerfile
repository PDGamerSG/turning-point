# Where stage.sh runs: a Linux with the few programs it uses, and nothing of Virtax.
FROM ubuntu:26.04 AS made
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends gcc libc6-dev
COPY dies.c /
RUN gcc -O1 -shared -fPIC -o /dies.so /dies.c

FROM ubuntu:26.04
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends openssl ca-certificates iproute2 \
    && rm -rf /var/lib/apt/lists/*
COPY --from=made /dies.so /dies.so
