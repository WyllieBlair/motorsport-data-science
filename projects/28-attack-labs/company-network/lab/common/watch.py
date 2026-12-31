"""Run one command and record every program it starts and every guarded file it opens.

Usage (as root): watch.py <run-as user> <session id> <command>

On a real Linux server auditd or an EDR agent does this job. Neither can be
installed here, because the lab's images are built from Python packages only, so
this uses the same kernel feature a debugger does (ptrace). The watcher runs as
root, outside the user's control, and also follows programs that gain root's
powers on the way. It needs the SYS_PTRACE capability.
"""
import ctypes
import os
import pwd
import struct
import sys

from ship import ship

# Opening anything below these is recorded, like an auditd watch rule.
GUARDED = ("/opt/apex/", "/root/")

SYSCALL, SEIZE, INTERRUPT, SYSCALL_INFO = 24, 0x4206, 0x4207, 0x420E
FORK, VFORK, CLONE, EXEC = 1, 2, 3, 4  # event numbers; option bits are 1 << number
OPTIONS = 1 | 1 << FORK | 1 << VFORK | 1 << CLONE | 1 << EXEC | 0x100000  # die with the watcher
WALL = 0x40000000
OPENS = {  # architecture -> {system call number: which argument is the path}
    0xC000003E: {2: 0, 257: 1, 437: 1},  # x86-64: open, openat, openat2
    0xC00000B7: {56: 1, 437: 1},         # arm64: openat, openat2
}

libc = ctypes.CDLL(None, use_errno=True)
libc.ptrace.argtypes = [ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p]
libc.ptrace.restype = ctypes.c_long


def read_proc(pid: int, name: str) -> str:
    try:
        with open(f"/proc/{pid}/{name}", "rb") as handle:
            return handle.read().replace(b"\0", b" ").decode(errors="replace").strip()
    except OSError:
        return ""


def user_name(uid: str) -> str:
    try:
        return pwd.getpwuid(int(uid)).pw_name
    except (KeyError, ValueError):
        return uid


def describe(pid: int) -> dict:
    status = dict(line.split(":", 1) for line in read_proc(pid, "status").splitlines() if ":" in line)
    real, effective = (status.get("Uid", "? ?").split() + ["?", "?"])[:2]
    try:
        image = os.readlink(f"/proc/{pid}/exe")
    except OSError:
        image = ""
    return {
        "Image": image,
        "CommandLine": read_proc(pid, "cmdline"),
        "ParentCommandLine": read_proc(int(status.get("PPid", "0")), "cmdline"),
        "User": user_name(real),
        "EffectiveUser": user_name(effective),
        "ProcessId": pid,
    }


def opened_path(pid: int, address: int) -> str:
    """The file a process is about to open, or "" if it is not a guarded one."""
    try:
        with open(f"/proc/{pid}/mem", "rb", buffering=0) as memory:
            memory.seek(address)
            # Stop at the page boundary: the next page may not exist.
            text = memory.read(4096 - address % 4096)
            if b"\0" not in text:
                text += memory.read(4096)
        path = os.fsdecode(text.split(b"\0", 1)[0])
        path = os.path.realpath(os.path.join(os.readlink(f"/proc/{pid}/cwd"), path))
    except (OSError, ValueError):
        return ""
    return path if path.startswith(GUARDED) else ""


def child(run_as: str, command: str, ready: int) -> None:
    if run_as:
        record = pwd.getpwnam(run_as)
        os.setgroups([])
        os.setgid(record.pw_gid)
        os.setuid(record.pw_uid)
        os.environ["HOME"] = record.pw_dir
        os.chdir(record.pw_dir)
    for secret in ("SSH_PASS", "LOG_HOST"):
        os.environ.pop(secret, None)
    os.read(ready, 1)  # wait until the watcher is attached
    os.execv("/bin/sh", ["sh", "-c", command])


def watch(run_as: str, session: str, command: str) -> int:
    ready, go = os.pipe()
    first = os.fork()
    if first == 0:
        try:
            child(run_as, command, ready)
        finally:
            os._exit(127)
    # The watcher must attach from its side. If the child asked to be watched
    # (PTRACE_TRACEME), the kernel would judge the watcher by the child's own
    # rights and quietly ignore set-user-ID on everything it runs.
    if libc.ptrace(SEIZE, first, None, OPTIONS) != 0:
        raise OSError(ctypes.get_errno(), "cannot watch the command: is SYS_PTRACE missing?")
    libc.ptrace(INTERRUPT, first, None, None)
    os.waitpid(first, WALL)
    libc.ptrace(SYSCALL, first, None, None)
    os.write(go, b"!")
    result, pending, seen = 0, {}, set()
    info = ctypes.create_string_buffer(88)
    while True:
        try:
            pid, status = os.waitpid(-1, WALL)
        except ChildProcessError:
            return result
        if os.WIFEXITED(status) or os.WIFSIGNALED(status):
            if pid == first:
                result = os.waitstatus_to_exitcode(status)
            continue
        stopped_by, event, deliver = os.WSTOPSIG(status), status >> 16, 0
        if stopped_by == 5 | 0x80:  # entering or leaving a system call
            if libc.ptrace(SYSCALL_INFO, pid, len(info), ctypes.addressof(info)) > 0:
                stage, arch = info.raw[0], struct.unpack_from("I", info.raw, 4)[0]
                if stage == 1:
                    number, *args = struct.unpack_from("7Q", info.raw, 24)
                    which = OPENS.get(arch, {}).get(number)
                    if which is not None:
                        pending[pid] = opened_path(pid, args[which])
                elif stage == 2 and (path := pending.pop(pid, "")):
                    worked = struct.unpack_from("q", info.raw, 24)[0] >= 0
                    who = describe(pid)
                    if (pid, who["CommandLine"], path, worked) not in seen:
                        seen.add((pid, who["CommandLine"], path, worked))
                        ship("file", session=session, TargetFilename=path,
                             outcome="opened" if worked else "refused", **who)
        elif stopped_by == 5 and event == EXEC:
            ship("process", session=session, **describe(pid))
        elif event:
            pass  # a new process or thread, already being followed
        elif stopped_by != 5:
            deliver = stopped_by  # an ordinary signal: pass it on
        libc.ptrace(SYSCALL, pid, None, deliver)


if __name__ == "__main__":
    sys.exit(watch(*sys.argv[1:4]) & 0xFF)
