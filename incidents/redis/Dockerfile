# The official image, unchanged, and our scripts.
FROM docker.io/library/redis:7.4-alpine
COPY main.sh arm.sh redis.sh state.sh solved.sh /incident/
RUN chmod 755 /incident/*.sh
CMD ["/incident/main.sh"]
