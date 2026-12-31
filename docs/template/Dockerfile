# Any image will do that has `sh` and `timeout`, as Alpine and Debian do.
FROM docker.io/library/alpine:3.22
COPY main.sh worker.sh arm.sh state.sh solved.sh /incident/
RUN chmod 755 /incident/*.sh && mkdir /data && touch /data/sent
CMD ["/incident/main.sh"]
