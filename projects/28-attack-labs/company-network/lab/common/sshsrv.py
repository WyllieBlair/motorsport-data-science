"""A small SSH server for the lab hosts, built on asyncssh.

It speaks the real SSH protocol. Clients authenticate with a password and run
commands (`ssh user@host "<command>"`). Each command runs in a real shell; if
RUN_AS names an unprivileged user, the command is dropped to that user first,
so a privilege-escalation bug on the host is genuinely exploitable.

Configured entirely by environment variables:
  SSH_USER   the one account that may log in
  SSH_PASS   its password
  RUN_AS     OS user to run commands as (empty = run as the server, i.e. root)
  HOST_KEY   path to the server's host key
  LOG_HOST   where to send login and command records (empty = no logging)

This stands in for OpenSSH only because the lab's build environment cannot
install system packages; the weaknesses it carries (password auth, password
reuse, command execution dropped to a user with a SUID escalation path) are the
same ones a real server would have.
"""
import asyncio
import os
import pwd
import sys
import uuid

import asyncssh

from ship import LOG_HOST, ship

SSH_USER = os.environ["SSH_USER"]
SSH_PASS = os.environ["SSH_PASS"]
RUN_AS = os.environ.get("RUN_AS", "")
HOST_KEY = os.environ.get("HOST_KEY", "/opt/ssh_host_key")


def drop_privileges() -> None:
    """preexec hook: become RUN_AS before the command runs, if one is set."""
    if not RUN_AS:
        return
    record = pwd.getpwnam(RUN_AS)
    os.setgroups([])
    os.setgid(record.pw_gid)
    os.setuid(record.pw_uid)
    os.environ["HOME"] = record.pw_dir
    os.chdir(record.pw_dir)


class Server(asyncssh.SSHServer):
    def connection_made(self, conn):
        self.conn = conn
        conn.set_extra_info(session=uuid.uuid4().hex[:12])

    def begin_auth(self, username):
        return True  # always require a password

    def password_auth_supported(self):
        return True

    def validate_password(self, username, password):
        right = username == SSH_USER and password == SSH_PASS
        address, port = self.conn.get_extra_info("peername")[:2]
        ship("ssh", User=username, outcome="success" if right else "failure",
             src_ip=address, src_port=port, session=self.conn.get_extra_info("session"))
        return right


async def handle(process):
    command = process.command or "/bin/sh -c 'echo interactive shell not needed'"
    pipes = {"stdout": asyncio.subprocess.PIPE, "stderr": asyncio.subprocess.STDOUT}
    if LOG_HOST:  # the watcher drops to RUN_AS itself, after it starts recording
        proc = await asyncio.create_subprocess_exec(
            sys.executable, "/opt/watch.py", RUN_AS, process.get_extra_info("session"), command, **pipes)
    else:
        proc = await asyncio.create_subprocess_shell(command, preexec_fn=drop_privileges, **pipes)
    out, _ = await proc.communicate()
    process.stdout.write(out.decode(errors="replace"))
    process.exit(proc.returncode or 0)


async def main():
    if not os.path.exists(HOST_KEY):
        key = asyncssh.generate_private_key("ssh-ed25519")
        key.write_private_key(HOST_KEY)
    await asyncssh.create_server(
        Server, "", 22,
        server_host_keys=[HOST_KEY],
        process_factory=handle,
    )
    await asyncio.Event().wait()  # run forever


if __name__ == "__main__":
    asyncio.run(main())
