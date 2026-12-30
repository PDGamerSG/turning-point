# The two programs of etcd's official image, unchanged, in a Debian that has a shell.
FROM gcr.io/etcd-development/etcd:v3.6.18 AS etcd

FROM docker.io/library/debian:trixie-slim
COPY --from=etcd /usr/local/bin/etcd /usr/local/bin/etcdctl /usr/local/bin/
COPY etcd.sh main.sh arm.sh state.sh solved.sh /incident/
RUN chmod 755 /incident/*.sh
CMD ["/incident/main.sh"]
