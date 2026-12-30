"""A pretend Linux shell. It answers common commands from fixed text and never runs anything."""

import re

HOST = "web-02"
MAX_LINE = 4096  # characters of one line that are answered; the recorder has its own limit
MAX_PARTS = 40  # commands on one line
PASSWD = """root:x:0:0:root:/root:/bin/bash
daemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin
www-data:x:33:33:www-data:/var/www:/usr/sbin/nologin
sshd:x:105:65534::/run/sshd:/usr/sbin/nologin
backup:x:1001:1001::/home/backup:/bin/bash
"""
CPU = "".join(f"processor\t: {i}\nvendor_id\t: GenuineIntel\nmodel name\t: Intel(R) Xeon(R) CPU E5-2680 v4 @ 2.40GHz\n"
              "cpu MHz\t\t: 2399.998\ncpu cores\t: 1\n\n" for i in range(2))
FILES = {
    "/etc/passwd": PASSWD,
    "/etc/hostname": HOST + "\n",
    "/etc/issue": "Ubuntu 24.04.1 LTS \\n \\l\n\n",
    "/etc/os-release": 'PRETTY_NAME="Ubuntu 24.04.1 LTS"\nNAME="Ubuntu"\nVERSION_ID="24.04"\nID=ubuntu\n',
    "/proc/cpuinfo": CPU,
    "/proc/meminfo": "MemTotal:        2014520 kB\nMemFree:          812344 kB\nMemAvailable:    1510220 kB\n",
    "/proc/uptime": "3628801.44 7101223.10\n",
    "/proc/version": "Linux version 6.8.0-45-generic (buildd@lcy02-amd64-075) (gcc 13.2.0) #45-Ubuntu SMP\n",
    "/root/notes.txt": "move backups off this box before christmas\n",
}
FOLDERS = {"/": "bin boot dev etc home lib proc root run sbin srv tmp usr var", "/root": "notes.txt", "/tmp": "", "/var": "log www",
           "/home": "backup", "/var/www": "html", "/etc": "hostname issue os-release passwd ssh", "/var/tmp": "", "/dev/shm": ""}
UNAME = {"s": "Linux", "n": HOST, "r": "6.8.0-45-generic", "v": "#45-Ubuntu SMP PREEMPT_DYNAMIC Fri Aug 30 12:02:04 UTC 2024",
         "m": "x86_64", "p": "x86_64", "i": "x86_64", "o": "GNU/Linux"}
FIXED = {
    "id": "uid=0(root) gid=0(root) groups=0(root)\n",
    "nproc": "2\n",
    "hostname": HOST + "\n",
    "arch": "x86_64\n",
    "w": " 03:12:44 up 42 days,  0:00,  1 user,  load average: 0.03, 0.05, 0.01\nUSER     TTY      FROM             LOGIN@   IDLE   JCPU   PCPU WHAT\nroot     pts/0    -                03:12    0.00s  0.01s  0.00s w\n",
    "uptime": " 03:12:44 up 42 days,  0:00,  1 user,  load average: 0.03, 0.05, 0.01\n",
    "free": "               total        used        free      shared  buff/cache   available\nMem:         2014520      504300      812344        1184      697876     1510220\nSwap:              0           0           0\n",
    "df": "Filesystem     1K-blocks    Used Available Use% Mounted on\n/dev/vda1       40581564 6120404  34444776  16% /\n",
    "ps": "    PID TTY          TIME CMD\n   1204 pts/0    00:00:00 bash\n   1311 pts/0    00:00:00 ps\n",
    "lscpu": "Architecture:             x86_64\nCPU(s):                   2\nModel name:               Intel(R) Xeon(R) CPU E5-2680 v4 @ 2.40GHz\n",
}
QUIET = {"chmod", "chown", "mkdir", "rm", "cp", "mv", "touch", "export", "unset", "set", "history", "kill", "pkill", "killall", "chattr",
         "sleep", "true", "sync", "ulimit", "nohup", "crontab"}
FETCH = {"wget", "curl", "tftp", "ftpget", "ftp"}


def split(line: str) -> list[tuple[str, str]]:
    """Commands on a line, each with what joined it to the one before. Quotes are respected."""
    parts, word, quote, joiner, i = [], "", "", ";", 0
    while i < len(line):
        c, two = line[i], line[i:i + 2]
        if quote:
            quote = "" if c == quote else quote
        elif c == "\\":
            word += c
            i += 1
            c = line[i:i + 1]
        elif c in "'\"":
            quote = c
        elif two in ("&&", "||") or c in ";|\n" or (c == "&" and line[i - 1:i] != ">" and line[i + 1:i + 2] != ">"):
            parts.append((joiner, word.strip()))
            joiner = two if two in ("&&", "||") else {"|": "|"}.get(c, ";")
            word, i = "", i + len(joiner if joiner in ("&&", "||") else c)
            continue
        word += c
        i += 1
    parts.append((joiner, word.strip()))
    return [part for part in parts if part[1]][:MAX_PARTS]


def words(command: str) -> list[str]:
    """Rough word splitting that never fails, unlike shlex on an unfinished quote."""
    found = re.findall(r"""(?:[^\s"']|"[^"]*"?|'[^']*'?)+""", command)
    return [re.sub(r"""(["'])(.*?)(\1|$)""", r"\2", word, flags=re.S) for word in found]


def unescape(text: str) -> str:
    """What echo -e does with \\x41, \\101 and \\n."""
    def one(match: re.Match) -> str:
        if match[1]:
            return chr(int(match[1], 16))
        if match[2]:
            return chr(int(match[2], 8) & 255)
        return {"n": "\n", "t": "\t", "r": "\r", "\\": "\\"}[match[3]]
    return re.sub(r"\\(?:x([0-9a-fA-F]{1,2})|0?([0-7]{1,3})|([ntr\\]))", one, text)


class Shell:
    """One visitor's shell. It remembers only which folder they are in."""

    def __init__(self, user: str = "root"):
        self.user, self.folder, self.closed = user, "/root", False

    @property
    def prompt(self) -> str:
        return f"root@{HOST}:{'~' if self.folder == '/root' else self.folder}# "

    def path(self, name: str) -> str:
        name = re.sub(r"^~", "/root", name)
        steps: list[str] = []
        for step in (name if name.startswith("/") else f"{self.folder}/{name}").split("/"):
            if step == "..":
                steps = steps[:-1]
            elif step not in ("", "."):
                steps.append(step)
        return "/" + "/".join(steps)

    def answer(self, line: str) -> str:
        """The text a real machine might print. Text piped to another command goes to that command."""
        shown, last, worked = "", "", True
        for joiner, command in split(line[:MAX_LINE]):
            if self.closed:
                break
            if (joiner == "&&" and not worked) or (joiner == "||" and worked):
                continue
            if joiner == "|":
                last = self.filter(command, last)
            else:
                shown += last
                last, worked = self.one(command)
        return shown + last

    def filter(self, command: str, text: str) -> str:
        name, *rest = words(command) or [""]
        lines = text.splitlines(keepends=True)
        plain = [word for word in rest if not word.startswith("-")]
        if name in ("grep", "egrep"):
            wanted = plain[0] if plain else ""
            hits = [x for x in lines if (wanted.lower() in x.lower()) != ("-v" in rest)]
            return f"{len(hits)}\n" if "-c" in rest else "".join(hits)
        if name == "wc":
            return f"{len(lines)}\n" if "-l" in rest else f"{len(lines):7} {len(text.split()):7} {len(text):7}\n"
        if name in ("head", "tail"):
            count = re.search(r"\d+", " ".join(rest))
            n = min(int(count[0][:4]), 1000) if count else 10
            return "".join(lines[:n] if name == "head" else lines[-n:] if n else [])
        if name in ("sh", "bash", "tee", "xargs", "passwd", "chpasswd", "base64"):
            return ""
        return text  # sort, uniq, awk and the rest: close enough

    def one(self, command: str) -> tuple[str, bool]:
        """The reply to one command, and whether it "worked"."""
        everything = words(command)
        while everything and re.match(r"\w+=", everything[0]):  # settings in front of a command
            everything = everything[1:]
        hidden = bool(re.search(r"(?<!2)>", command))  # sent to a file, so nothing is shown
        args = [w for w in everything if not re.match(r"\d*>|<|&\d", w)]
        if args[:1] in (["sudo"], ["busybox"], ["nohup"], ["exec"]) and len(args) > 1:
            args = args[1:]
        if not args:
            return "", True
        name, rest = args[0].rsplit("/", 1)[-1] or args[0], args[1:]
        plain = [word for word in rest if not word.startswith("-")]
        text, worked = self.reply(name, args[0], rest, plain)
        return ("" if hidden else text), worked

    def reply(self, name: str, typed: str, rest: list[str], plain: list[str]) -> tuple[str, bool]:
        if name in ("exit", "logout"):
            self.closed = True
            return "", True
        if name in QUIET:
            return "", True
        if name == "echo":
            text = " ".join(rest[1:] if rest[:1] and re.fullmatch(r"-[neE]+", rest[0]) else rest)
            flags = rest[0] if rest and re.fullmatch(r"-[neE]+", rest[0]) else ""
            return (unescape(text) if "e" in flags else text) + ("" if "n" in flags else "\n"), True
        if name == "uname":
            letters = "".join(w[1:] for w in rest if re.fullmatch(r"-[a-z]+", w)) or "s"
            if "a" in letters:
                letters = "snrvmpio"
            return " ".join(UNAME[x] for x in "snrvmpio" if x in letters) + "\n", True
        if name == "whoami":
            return "root\n", True
        if name == "pwd":
            return self.folder + "\n", True
        if name == "cd":
            target = self.path(plain[0] if plain else "~")
            if target not in FOLDERS:
                return f"-bash: cd: {plain[0]}: No such file or directory\n", False
            self.folder = target
            return "", True
        if name == "ls":
            target = self.path(plain[0] if plain else ".")
            if target in FILES:
                return plain[0] + "\n", True
            if target not in FOLDERS:
                return f"ls: cannot access '{plain[0]}': No such file or directory\n", False
            return "".join(entry + "\n" for entry in FOLDERS[target].split()), True
        if name in ("cat", "head", "tail", "more", "less"):
            names = [w for w in plain if not w.isdigit()]
            missing = [w for w in names if self.path(w) not in FILES]
            return "".join(FILES.get(self.path(w), f"{name}: {w}: No such file or directory\n") for w in names), not missing
        if name in ("which", "type", "command"):
            return "".join(f"/usr/bin/{w}\n" for w in plain if w in FETCH | FIXED.keys() | {"python3", "perl"}), True
        if name in FETCH:  # the address is recorded, never visited
            place = re.sub(r"^\w+://", "", plain[0]).split("/")[0] if plain else ""
            if not place:
                return f"{name}: missing URL\n", False
            if re.fullmatch(r"[0-9.:]+", place):  # a bare number needs no looking up, so it has to fail another way
                return (f"curl: (28) Failed to connect to {place}: Connection timed out\n" if name == "curl"
                        else f"{name}: can't connect to remote host ({place}): Connection timed out\n"), False
            return (f"curl: (6) Could not resolve host: {place}\n" if name == "curl"
                    else f"{name}: unable to resolve host address '{place}'\n"), False
        if name in ("passwd", "chpasswd"):
            return f"{name}: password updated successfully\n", True
        if name in FIXED:
            return FIXED[name], True
        return f"-bash: {typed}: command not found\n", False
