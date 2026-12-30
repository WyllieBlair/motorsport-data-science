"""A decoy server. It offers a login over SSH and a login page over HTTP, lets nobody do anything, and writes down what they try.

    python honeypot.py                  # both decoys, reachable from this computer only
    python honeypot.py --listen 0.0.0.0 # reachable by others: read README.md first

Nothing a visitor sends is ever run, opened, saved as a file or fetched.
"""

import argparse
import asyncio
import hashlib
import hmac
import json
import os
import re
import secrets
import shutil
import time
from collections import Counter, OrderedDict
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs

import asyncssh

from decoy_shell import Shell

SSH_VERSION = "OpenSSH_9.6p1 Ubuntu-3ubuntu13.5"
LET_IN_AFTER = 3  # password attempts from one address before one "works"
MAX_TEXT = 2000  # characters kept of anything a visitor sent
MAX_COMMANDS = 200  # in one session
MAX_REQUEST = 8192  # bytes of a web request
MAX_REMEMBERED = 10_000  # addresses whose attempts are counted
LOGIN_PAGE = b"""<!doctype html><html><head><title>Device login</title></head><body><h1>Device login</h1>
<form method="post" action="/login"><label>User <input name="username"></label>
<label>Password <input name="password" type="password"></label><button>Log in</button></form></body></html>"""


def private_name(address: str, key: bytes) -> str:
    """The same address always gets the same code, and the code can't be turned back without the key."""
    return hmac.new(key, address.encode(), hashlib.sha256).hexdigest()[:12]


def load_key(folder: Path) -> bytes:
    path = folder / "address.key"
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
            file.write(secrets.token_bytes(32))
    return path.read_bytes()


class Recorder:
    """Writes one line of JSON per event to a file per day, and stops for the day at a size limit."""

    def __init__(self, folder: Path, daily_bytes: int = 50_000_000, spare_bytes: int = 500_000_000):
        self.folder, self.daily, self.spare = folder, daily_bytes, spare_bytes
        self.key = load_key(folder)
        self.day, self.written, self.full = "", 0, False

    def write(self, session: str, service: str, event: str, address: str, **details) -> None:
        now = datetime.now(timezone.utc)
        if now.date().isoformat() != self.day:
            self.day, self.full = now.date().isoformat(), False
            path = self.folder / f"{self.day}.jsonl"
            self.written = path.stat().st_size if path.exists() else 0
        if self.full:
            return
        entry = {"time": now.isoformat(timespec="milliseconds"), "session": session, "service": service,
                 "event": event, "source": private_name(address, self.key)}
        for name, value in details.items():
            if isinstance(value, str) and len(value) > MAX_TEXT:
                entry["cut"] = len(value)  # its real length
                value = value[:MAX_TEXT]
            entry[name] = value
        line = json.dumps(entry) + "\n"  # escapes line breaks and control characters, so nobody can fake an entry
        if self.written + len(line) > self.daily or shutil.disk_usage(self.folder).free < self.spare:
            self.full = True
            line = json.dumps({"time": entry["time"], "event": "log-full"}) + "\n"
        self.written += len(line)
        with (self.folder / f"{self.day}.jsonl").open("a", encoding="utf-8") as file:
            file.write(line)


class Door:
    """Shared limits, so no visitor or crowd can wear the machine out."""

    def __init__(self, recorder: Recorder, everyone: int = 200, each: int = 10, seconds: int = 180):
        self.recorder, self.everyone, self.each, self.seconds = recorder, everyone, each, seconds
        self.inside: Counter = Counter()
        self.attempts: OrderedDict[str, int] = OrderedDict()

    def enter(self, address: str) -> bool:
        if self.inside.total() >= self.everyone or self.inside[address] >= self.each:
            return False
        self.inside[address] += 1
        return True

    def leave(self, address: str) -> None:
        self.inside[address] -= 1
        if self.inside[address] <= 0:
            del self.inside[address]

    def guess(self, address: str) -> bool:
        """Count a password attempt, and say whether to pretend it was right."""
        count = self.attempts.pop(address, 0) + 1
        self.attempts[address] = count
        if len(self.attempts) > MAX_REMEMBERED:
            self.attempts.popitem(last=False)
        return count >= LET_IN_AFTER


class Visitor(asyncssh.SSHServer):
    """One SSH connection."""

    def __init__(self, door: Door):
        self.door, self.session, self.address = door, secrets.token_hex(6), ""
        self.started, self.admitted, self.commands = time.monotonic(), False, 0

    def note(self, event: str, **details) -> None:
        self.door.recorder.write(self.session, "ssh", event, self.address, **details)

    def connection_made(self, conn: asyncssh.SSHServerConnection) -> None:
        self.conn, self.address = conn, conn.get_extra_info("peername")[0]
        self.admitted = self.door.enter(self.address)
        if not self.admitted:
            conn.abort()
            return
        self.note("connect")
        self.timer = asyncio.get_running_loop().call_later(self.door.seconds, conn.abort)

    def connection_lost(self, exc: Exception | None) -> None:
        if self.admitted:
            self.timer.cancel()
            self.door.leave(self.address)
            self.note("end", seconds=round(time.monotonic() - self.started, 2),
                      client=str(self.conn.get_extra_info("client_version", "")))

    def begin_auth(self, username: str) -> bool:
        return True

    def password_auth_supported(self) -> bool:
        return True

    def validate_password(self, username: str, password: str) -> bool:
        let_in = self.door.guess(self.address)
        self.note("login", user=username, password=password, worked=let_in)
        return let_in

    # Asking to pass traffic on to somewhere else is a common use of a stolen login. Every kind is refused.
    def connection_requested(self, dest_host: str, dest_port: int, orig_host: str, orig_port: int) -> bool:
        self.note("relay", to=dest_host, port=dest_port)
        return False

    def server_requested(self, listen_host: str, listen_port: int) -> bool:
        self.note("relay", to=listen_host, port=listen_port)
        return False


async def talk(process: asyncssh.SSHServerProcess) -> None:
    """Answer commands from the pretend shell until the visitor leaves."""
    visitor: Visitor = process.get_extra_info("connection").get_owner()
    shell = Shell()

    def answer(line: str) -> str:
        visitor.commands += 1
        visitor.note("command", text=line)
        return shell.answer(line)

    try:
        if process.command is not None:
            process.stdout.write(answer(process.command))
        else:
            typing = process.get_terminal_type() is not None
            while not shell.closed and visitor.commands < MAX_COMMANDS:
                if typing:
                    process.stdout.write(shell.prompt)
                line = await process.stdin.readline()
                if not line:
                    break
                if line.strip():
                    process.stdout.write(answer(line.strip()))
                await process.stdout.drain()
        process.exit(0)
    except (asyncssh.BreakReceived, asyncssh.TerminalSizeChanged):
        process.exit(130)
    except (OSError, asyncssh.Error):
        process.close()


def read_request(raw: bytes) -> dict:
    """The parts of a web request worth keeping. Broken ones are kept too, because scanners send them."""
    head, _, body = raw.partition(b"\r\n\r\n")
    first, *lines = head.decode("latin-1").split("\r\n")
    match = re.fullmatch(r"([A-Z]{1,10}) (\S+) HTTP/1\.[01]", first)
    if not match:
        return {"broken": first}
    agent = next((x.partition(":")[2].strip() for x in lines if x.lower().startswith("user-agent:")), "")
    found = {"method": match[1], "path": match[2], "agent": agent}
    if body:
        found["body"] = body.decode("latin-1")
    return found


async def receive(reader: asyncio.StreamReader) -> bytes:
    raw = b""
    while b"\r\n\r\n" not in raw and len(raw) < MAX_REQUEST:
        chunk = await reader.read(1024)
        if not chunk:
            return raw
        raw += chunk
    length = re.search(rb"\r\ncontent-length: *(\d{1,6})\r\n", raw, re.I)
    whole = raw.find(b"\r\n\r\n") + 4 + int(length[1]) if length else len(raw)
    while len(raw) < min(whole, MAX_REQUEST) and (chunk := await reader.read(1024)):
        raw += chunk
    return raw[:MAX_REQUEST]


async def web(door: Door, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    """One web request: the login page, a refused login, or "not found"."""
    address, session = writer.get_extra_info("peername")[0], secrets.token_hex(6)
    if not door.enter(address):
        writer.transport.abort()
        return
    try:
        async with asyncio.timeout(15):
            request = read_request(await receive(reader))
            door.recorder.write(session, "http", "request", address, **request)
            path = request.get("path", "").partition("?")[0]
            status, body = ("404 Not Found", b"Not found") if "method" in request else ("400 Bad Request", b"")
            if path == "/":
                status, body = "200 OK", LOGIN_PAGE
            elif path == "/login" and request["method"] == "POST":
                form = parse_qs(request.get("body", ""), max_num_fields=20)
                door.recorder.write(session, "http", "login", address, user=form.get("username", [""])[0],
                                    password=form.get("password", [""])[0], worked=False)
                status, body = "401 Unauthorized", b"Wrong user or password"
            writer.write(f"HTTP/1.1 {status}\r\nServer: nginx\r\nContent-Type: text/html\r\nContent-Length: {len(body)}\r\n"
                         "Connection: close\r\n\r\n".encode() + (b"" if request.get("method") == "HEAD" else body))
            await writer.drain()
    except (TimeoutError, OSError, ValueError):
        pass
    finally:
        door.leave(address)
        writer.close()
        with suppress(OSError):
            await writer.wait_closed()


def host_key(folder: Path) -> asyncssh.SSHKey:
    """Kept between restarts, because a machine whose key keeps changing looks wrong."""
    path = folder / "host.key"
    if not path.exists():
        asyncssh.generate_private_key("ssh-ed25519").write_private_key(path)
        path.chmod(0o600)
    return asyncssh.read_private_key(path)


async def start(folder: Path, listen: str = "127.0.0.1", ssh_port: int = 2222, web_port: int = 8080, **limits):
    """Open both decoys. Port 0 picks a free one."""
    daily = limits.pop("daily_bytes", 50_000_000)
    door = Door(Recorder(folder, daily_bytes=daily), **limits)
    ssh = await asyncssh.create_server(
        lambda: Visitor(door), listen, ssh_port, server_host_keys=[host_key(folder)], process_factory=talk,
        server_version=SSH_VERSION, login_timeout=30, public_key_auth=False, host_based_auth=False, gss_host=None,
        agent_forwarding=False, x11_forwarding=False, allow_scp=False, errors="replace", max_sessions=4,
    )
    pages = await asyncio.start_server(lambda r, w: web(door, r, w), listen, web_port, limit=MAX_REQUEST)
    return ssh, pages


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--listen", default="127.0.0.1", help="address to listen on (default: this computer only)")
    parser.add_argument("--ssh-port", type=int, default=2222)
    parser.add_argument("--web-port", type=int, default=8080)
    parser.add_argument("--logs", type=Path, default=Path(__file__).parent / "data" / "logs")
    args = parser.parse_args()
    if hasattr(os, "geteuid") and os.geteuid() == 0 and args.listen != "127.0.0.1":
        raise SystemExit("Refusing to face the internet as root. Use the container in deploy/, or an ordinary user.")
    ssh, pages = await start(args.logs, args.listen, args.ssh_port, args.web_port)
    print(f"SSH decoy on {args.listen}:{args.ssh_port}, web decoy on {args.listen}:{args.web_port}, logs in {args.logs}")
    async with pages:
        await asyncio.gather(ssh.wait_closed(), pages.serve_forever())


if __name__ == "__main__":
    with suppress(KeyboardInterrupt):
        asyncio.run(main())
