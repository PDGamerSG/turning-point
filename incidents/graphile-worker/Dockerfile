# Three official packages, unchanged: PostgreSQL, Node.js, and Graphile Worker from npm.
FROM docker.io/library/node:24.24.0-alpine AS worker
WORKDIR /srv/shop
COPY package.json package-lock.json ./
RUN npm ci --omit=dev --ignore-scripts

FROM docker.io/library/postgres:17.12-alpine
ENV POSTGRES_HOST_AUTH_METHOD=trust
COPY --from=worker /usr/local/bin/node /usr/local/bin/node
COPY --from=worker /srv/shop /srv/shop
COPY tasks /srv/shop/tasks
COPY worker.sh /srv/shop/
COPY partner.js package.json /srv/partner/
COPY schema.sql /docker-entrypoint-initdb.d/shop.sql
COPY main.sh ready.sh arm.sh state.sql state.sh solved.sh /incident/
RUN chmod 755 /srv/shop/worker.sh /incident/*.sh && touch /srv/partner/done /srv/shop/worker.log \
    && chown -R postgres:postgres /srv/partner /srv/shop
CMD ["/incident/main.sh"]
