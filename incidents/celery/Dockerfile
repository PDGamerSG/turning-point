# RabbitMQ as Debian packages it and Celery as it is on PyPI, unchanged. ROLE says which machine this is.
# iproute2 is for Turning Point: it joins the machines of a copy by an overlay network.
FROM docker.io/library/python:3.13-slim-trixie
RUN apt-get update -qq && apt-get install -y -qq --no-install-recommends iproute2 procps rabbitmq-server > /dev/null \
    && rm -rf /var/lib/apt/lists/* /var/lib/rabbitmq/*
COPY requirements.txt /incident/
RUN pip install --quiet --no-cache-dir --root-user-action=ignore --requirement /incident/requirements.txt
COPY rabbitmq.conf rabbitmq-env.conf /etc/rabbitmq/
COPY main.sh broker.sh worker.sh ready.sh state.sh solved.sh shop.py provider.py look.py arm.py /incident/
RUN chmod 755 /incident/*.sh /incident/provider.py /incident/look.py /incident/arm.py && mkdir -p /srv/provider
# So that `celery --app shop` finds shop.py from any folder.
ENV PYTHONPATH=/incident PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
CMD ["/incident/main.sh"]
