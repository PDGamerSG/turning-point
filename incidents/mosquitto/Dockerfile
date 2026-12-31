FROM docker.io/library/eclipse-mosquitto:2.0.22
COPY broker.sh warehouse.sh shop.sh main.sh arm.sh state.sh solved.sh /incident/
COPY mosquitto.conf /etc/mosquitto.conf
# Not /mosquitto/data: the official image declares that folder as a volume, and we want one single disk.
RUN chmod 755 /incident/*.sh && mkdir -p /data/broker && touch /data/booked \
    && echo spring > /data/warehouse.password \
    && mosquitto_passwd -c -b /data/broker/passwords warehouse spring \
    && mosquitto_passwd -b /data/broker/passwords shop shop \
    && chown -R mosquitto:mosquitto /data/broker
ENTRYPOINT []
CMD ["/incident/main.sh"]
