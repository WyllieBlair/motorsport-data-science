"""Run the staff portal with an access log, and its check that the intranet is up.

The log uses the usual web server field names. It records the username someone
typed, but never the password.
"""
import os
import socket
import threading
import time

from flask import request

import app as portal
from ship import ship


@portal.app.after_request
def record(response):
    ship("web", **{
        "c-ip": request.remote_addr,
        "cs-method": request.method,
        "cs-uri-stem": request.path,
        "cs-uri-query": request.args.get("q", ""),
        "cs-username": request.form.get("username", ""),
        "cs-user-agent": request.headers.get("User-Agent", ""),
        "sc-status": response.status_code,
        "sc-bytes": response.calculate_content_length() or 0,
    })
    return response


def check_intranet() -> None:
    """Connect to the intranet now and then, without logging in, to see that it answers."""
    while True:
        time.sleep(float(os.environ.get("CHECK_EVERY", "7.5")))
        try:
            socket.create_connection(("intranet", 22), timeout=2).close()
        except OSError:
            pass


if __name__ == "__main__":
    portal.init_db()
    threading.Thread(target=check_intranet, daemon=True).start()
    portal.app.run(host="0.0.0.0", port=80)
