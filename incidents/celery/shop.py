"""The shop's background tasks. Celery runs them on two workers."""

import requests
from celery import Celery

PROVIDER = "http://broker:8080"
"""The payment provider. Its stand-in runs on the broker's machine, because a copy has no way out."""

app = Celery("shop", broker="amqp://shop:shop@broker//")
app.conf.broker_transport_options = {"confirm_publish": True}  # sent means that RabbitMQ has it on its disk


@app.task
def refund(order: int, euros: int) -> None:
    requests.post(f"{PROVIDER}/refunds", json={"order": order, "euros": euros}).raise_for_status()


@app.task
def fetch_statement(hour: str) -> None:
    """Every hour: what has the provider booked?"""
    requests.get(f"{PROVIDER}/statements/{hour}").raise_for_status()
