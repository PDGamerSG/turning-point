#!/bin/sh
# RabbitMQ, and the stand-in for the payment provider, which is somewhere else in real life.
set -eu
chown rabbitmq:rabbitmq /var/lib/rabbitmq
setsid /incident/provider.py > /tmp/provider.log 2>&1 < /dev/null &
setsid rabbitmq-server > /tmp/rabbitmq.log 2>&1 < /dev/null &
