#!/usr/bin/env python3
"""The payment provider: it books every refund it is asked for. Its statements never come."""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BOOK = Path("/srv/provider/refunds")
ONE_AT_A_TIME = threading.Lock()


class Provider(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        wanted = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        with ONE_AT_A_TIME, BOOK.open("a") as book:
            book.write(json.dumps(wanted) + "\n")
            book.flush()
            os.fsync(book.fileno())
        self.send_response(201)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:
        threading.Event().wait()  # taken, and never answered


ThreadingHTTPServer(("", 8080), Provider).serve_forever()
