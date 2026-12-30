# The official image, unchanged. We add files, allow prepared transactions, and start it from a program that
# stays when the server is restarted.
FROM docker.io/library/postgres:17-trixie
ENV POSTGRES_HOST_AUTH_METHOD=trust
COPY schema.sql /docker-entrypoint-initdb.d/shop.sql
COPY batch.sql /srv/batch.sql
COPY main.sh arm.sh state.sql state.sh solved.sh /incident/
RUN chmod 755 /incident/*.sh
CMD ["/incident/main.sh"]
