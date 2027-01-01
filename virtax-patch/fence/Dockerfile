# Where stage.sh runs: a Linux with the few programs it uses, and nothing of Virtax.
FROM ubuntu:26.04
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends openssl ca-certificates iproute2 \
    && rm -rf /var/lib/apt/lists/*
