# The official image, unchanged. We add files, switch on one of its own options, and start it from a program
# that stays when the server is restarted.
FROM docker.io/library/postgres:17-trixie
ENV POSTGRES_HOST_AUTH_METHOD=trust
COPY schema.sql /docker-entrypoint-initdb.d/
COPY payouts.sql payouts.sh /srv/payouts/
COPY main.sh arm.sh state.sql state.sh solved.sh /incident/
RUN chmod 755 /srv/payouts/payouts.sh /incident/*.sh && install -d -o postgres -g postgres /srv/bank
CMD ["/incident/main.sh"]
