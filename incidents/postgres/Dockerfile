# The official image, unchanged. We add files, switch on one of its own options, and start it from a program
# that stays when the server is restarted.
FROM docker.io/library/postgres:17-trixie
ENV POSTGRES_HOST_AUTH_METHOD=trust
COPY schema.sql /docker-entrypoint-initdb.d/1-bank.sql
COPY batch/schema.sql /docker-entrypoint-initdb.d/2-books.sql
COPY payouts.sql payouts.sh /srv/payouts/
COPY batch/417.sql batch/417-prepared.sql batch/run.sh /srv/batch/
COPY main.sh arm.sh state.sql state.sh solved.sh /incident/
COPY batch/arm.sh batch/state.sql batch/state.sh batch/solved.sh /incident/batch/
RUN chmod 755 /srv/*/*.sh /incident/*.sh /incident/batch/*.sh && install -d -o postgres -g postgres /srv/bank \
    && seq 436 | awk '{ print "417," $1 "," 1000 + $1 * 37 % 900 "," 100 + $1 * 7919 % 3000 }' > /srv/batch/417.csv
CMD ["/incident/main.sh"]
