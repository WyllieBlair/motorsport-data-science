"""The log server: stamp each event with its arrival time and append it to one file."""
import json
import socketserver
import threading
import time

lock = threading.Lock()
out = open("/out/events.jsonl", "a", buffering=1)


class Receiver(socketserver.StreamRequestHandler):
    def handle(self):
        for line in self.rfile:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            with lock:
                out.write(json.dumps({"ts": round(time.time(), 4), **event}) + "\n")


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True


Server(("", 5140), Receiver).serve_forever()
