# Use an OCI image with `sh` and `timeout`, such as Alpine or Debian.
FROM docker.io/library/alpine:3.22
COPY main.sh worker.sh arm.sh state.sh solved.sh /incident/
RUN chmod 755 /incident/*.sh && mkdir /data && touch /data/sent
CMD ["/incident/main.sh"]
