"""Send log events off the machine they happened on, one JSON line each.

An intruder who takes over a server can wipe the logs kept on it. So every host
sends its events to a separate log server the moment they happen.
"""
import json
import os
import socket
import threading

LOG_HOST = os.environ.get("LOG_HOST", "")
HOST_NAME = os.environ.get("HOST_NAME", socket.gethostname())

_lock = threading.Lock()
_connection = None


def ship(source: str, **fields) -> None:
    """Send one event. Losing the log server must never stop the service itself."""
    global _connection
    if not LOG_HOST:
        return
    line = (json.dumps({"source": source, "host": HOST_NAME, **fields}) + "\n").encode()
    with _lock:
        for _attempt in range(2):
            try:
                if _connection is None:
                    _connection = socket.create_connection((LOG_HOST, 5140), timeout=5)
                _connection.sendall(line)
                return
            except OSError:
                _connection = None
