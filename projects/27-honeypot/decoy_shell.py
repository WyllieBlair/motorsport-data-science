"""A pretend Linux shell. It answers common commands from fixed text and never runs anything."""

import re

HOST = "web-02"
MAX_LINE = 4096  # characters of one line that are answered; the recorder has its own limit
MAX_PARTS = 40  # commands on one line
MAX_MADE = 20  # files and folders a visitor can seem to make
MAX_FILE = 2000  # characters in each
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
FOLDERS = {"/": "bin boot dev etc home lib proc root run sbin srv tmp usr var", "/root": "notes.txt", "/root/.ssh": "", "/tmp": "", "/var": "log www",
           "/home": "backup", "/var/www": "html", "/etc": "hostname issue os-release passwd ssh", "/var/tmp": "", "/var/run": "", "/dev": "null shm tty", "/dev/shm": ""}
UNAME = {"s": "Linux", "n": HOST, "r": "6.8.0-45-generic", "v": "#45-Ubuntu SMP PREEMPT_DYNAMIC Fri Aug 30 12:02:04 UTC 2024",
         "m": "x86_64", "p": "x86_64", "i": "x86_64", "o": "GNU/Linux"}
FIXED = {
    "id": "uid=0(root) gid=0(root) groups=0(root)\n",
    "nproc": "2\n",
    "hostname": HOST + "\n",
    "arch": "x86_64\n",
    "w": " 03:12:44 up 42 days,  0:00,  1 user,  load average: 0.03, 0.05, 0.01\nUSER     TTY      FROM             LOGIN@   IDLE   JCPU   PCPU WHAT\nroot     pts/0    -                03:12    0.00s  0.01s  0.00s w\n",
    "uptime": " 03:12:44 up 42 days,  0:00,  1 user,  load average: 0.03, 0.05, 0.01\n",
    "free -m": "               total        used        free      shared  buff/cache   available\nMem:            1967         492         793           1         681        1474\nSwap:              0           0           0\n",
    "free": "               total        used        free      shared  buff/cache   available\nMem:         2014520      504300      812344        1184      697876     1510220\nSwap:              0           0           0\n",
    "mount": "/dev/vda1 on / type ext4 (rw,relatime,discard,errors=remount-ro)\nproc on /proc type proc (rw,nosuid,nodev,noexec,relatime)\ntmpfs on /dev/shm type tmpfs (rw,nosuid,nodev)\n",
    "top": "top - 03:12:44 up 42 days,  0:00,  1 user,  load average: 0.03, 0.05, 0.01\nTasks:  92 total,   1 running,  91 sleeping,   0 stopped,   0 zombie\n%Cpu(s):  0.3 us,  0.2 sy,  0.0 ni, 99.5 id,  0.0 wa\n",
    "df": "Filesystem     1K-blocks    Used Available Use% Mounted on\n/dev/vda1       40581564 6120404  34444776  16% /\n",
    "ps": "    PID TTY          TIME CMD\n   1204 pts/0    00:00:00 bash\n   1311 pts/0    00:00:00 ps\n",
    "lscpu": "Architecture:             x86_64\nCPU(s):                   2\nModel name:               Intel(R) Xeon(R) CPU E5-2680 v4 @ 2.40GHz\n",
}
QUIET = {"chmod", "chown", "cp", "mv", "touch", "export", "unset", "set", "history", "kill", "pkill", "killall", "chattr",
         "sleep", "true", "sync", "ulimit", "nohup"}
FETCH = {"wget", "curl", "tftp", "ftpget", "ftp"}
PROGRAMS = {f"/usr/bin/{name}" for name in FETCH | FIXED.keys() | {"python3", "perl", "ls", "cat", "chmod"} if " " not in name}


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
    """One visitor's shell. It remembers which folder they are in and a few small files, because bots write one to test it."""

    def __init__(self, user: str = "root"):
        self.user, self.folder, self.closed = user, "/root", False
        self.files, self.folders = dict(FILES), dict(FOLDERS)  # in memory only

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
        line = re.sub(r"\$\(which (\w+)\)|`which (\w+)`", lambda m: "/usr/bin/" + (m[1] or m[2]), line[:MAX_LINE])
        for joiner, command in split(line):
            if self.closed:
                break
            if (joiner == "&&" and not worked) or (joiner == "||" and worked):
                continue
            if joiner == "|":
                bare, targets = self.sent(command)
                last = self.save(targets, self.filter(bare, last))[0]
            else:
                shown += last
                last, worked = self.one(command)
        return shown + last

    def sent(self, command: str) -> tuple[str, list[tuple[str, bool]]]:
        """The command without its "> file" parts, and those files with whether to add to them."""
        targets = []

        def take(match: re.Match) -> str:
            if not match[2]:
                return match[0]  # quoted text
            if match[1] != "2" and match[3] and not match[3].startswith("&"):
                targets.append((match[3].strip("\"'"), match[2] == ">>"))
            return " "
        return re.sub(r"""\"[^\"]*\"|'[^']*'|([\d&])?(>>?)\s*("[^"]*"|'[^']*'|[^\s"'<>]*)""", take, command), targets

    def save(self, targets: list[tuple[str, bool]], text: str) -> tuple[str, bool]:
        """Keep output that was sent to a file instead of showing it."""
        for typed, add in targets:
            name = self.path(typed)
            folder = name.rpartition("/")[0] or "/"
            if name in self.folders or folder not in self.folders:
                return f"-bash: {typed}: {'Is a directory' if name in self.folders else 'No such file or directory'}\n", False
            if folder != "/dev" and (name in self.files or self.room()):
                self.files[name] = ((self.files.get(name, "") if add else "") + text)[:MAX_FILE]
        return ("" if targets else text), True

    def room(self) -> bool:
        return len(self.files) + len(self.folders) < len(FILES) + len(FOLDERS) + MAX_MADE

    def inside(self, folder: str) -> list[str]:
        """What a folder holds, with anything the visitor made there."""
        made = [name.rpartition("/")[2] for name in [*self.files, *self.folders] if (name.rpartition("/")[0] or "/") == folder and name != "/"]
        return sorted({*self.folders[folder].split(), *made})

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
        if name == "awk" and (picked := re.fullmatch(r"\{\s*print\s+([$\d, ]+);?\s*\}", plain[0] if plain else "")):
            columns = [int(n[:3]) for n in re.findall(r"\$(\d+)", picked[1])]
            return "".join(" ".join(([row.strip("\n"), *row.split()] + [""] * 1000)[n] for n in columns) + "\n" for row in lines)
        return text  # sort, uniq, awk and the rest: close enough

    def one(self, command: str) -> tuple[str, bool]:
        """The reply to one command, and whether it "worked"."""
        bare, targets = self.sent(command)
        args = [w for w in words(bare) if not w.startswith("<")]
        while args and re.match(r"\w+=", args[0]):  # settings in front of a command
            args = args[1:]
        if args[:1] in (["sudo"], ["busybox"], ["nohup"], ["exec"]) and len(args) > 1:
            args = args[1:]
        if not args:
            return self.save(targets, "")
        name, rest = args[0].rsplit("/", 1)[-1] or args[0], args[1:]
        plain = [word for word in rest if not word.startswith("-")]
        text, worked = self.reply(name, args[0], rest, plain)
        text, saved = self.save(targets, text)
        return text, worked and saved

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
            if target not in self.folders:
                return f"-bash: cd: {plain[0]}: No such file or directory\n", False
            self.folder = target
            return "", True
        if name == "mkdir":
            for target in map(self.path, plain):
                if self.room() and (target.rpartition("/")[0] or "/") in self.folders and target not in self.files:
                    self.folders.setdefault(target, "")
            return "", True
        if name == "rm":
            for target in map(self.path, plain):
                for made in [x for x in self.files if (x == target or x.startswith(target + "/")) and x not in FILES]:
                    del self.files[made]
            return "", True
        if name == "ls":
            target = self.path(plain[0] if plain else ".")
            if target in self.files or target in PROGRAMS:
                long = "-rwxr-xr-x 1 root root 136K Apr  5  2024 " if any(w.startswith("-") and "l" in w for w in rest) else ""
                return f"{long}{plain[0]}\n", True
            if target not in self.folders:
                return f"ls: cannot access '{plain[0]}': No such file or directory\n", False
            return "".join(entry + "\n" for entry in self.inside(target)
                           if entry[0] != "." or re.search(r"(^| )-[a-zA-Z]*[aA]", " ".join(rest))), True
        if name in ("cat", "head", "tail", "more", "less"):
            names = [w for w in plain if not w.isdigit()]
            missing = [w for w in names if self.path(w) not in self.files]
            return "".join(self.files.get(self.path(w), f"{name}: {w}: No such file or directory\n") for w in names), not missing
        if name in ("which", "type", "command"):
            return "".join(f"/usr/bin/{w}\n" for w in plain if f"/usr/bin/{w}" in PROGRAMS), True
        if name == "crontab":
            return ("no crontab for root\n", False) if "-l" in rest else ("", True)
        if name == "free" and "-m" in rest:
            return FIXED["free -m"], True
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
        return f"-bash: {typed}: {'No such file or directory' if '/' in typed else 'command not found'}\n", False
