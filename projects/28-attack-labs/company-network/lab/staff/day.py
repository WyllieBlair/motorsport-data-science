"""One ordinary working day at Apex Pit Systems, played 120 times faster than life.

Usage: day.py <home|roaming|office|monitor> <day number>

Four people use the portal, the admin looks after it over SSH, and an engineer
works on the internal server. The awkward moments are deliberate, because they
are what makes a detection rule cry wolf: mistyped passwords, names with an
apostrophe, an admin logging in from a hotel, automation that sends its code
encoded, and someone borrowing a privileged tool for a quick sum.

How often each thing happens is my guess. The day number is the random seed, so
the same day can be played again.
"""
import base64
import os
import random
import socket
import sys
import threading
import time

import paramiko
import requests

SPEED = 120
HOURS = 8
PLACE, DAY = sys.argv[1], int(sys.argv[2])
HARDENED = os.environ.get("MODE") == "hardened"
PORTAL = "http://portal:80"
BROWSER = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Firefox/146.0"}

WEB_PASSWORDS = {"t.hughes": "summer2023", "a.khan": "Falcon99", "s.webb": "redbull01", "m.rossi": "pitwall"}
MARCO = ("portal", "mrossi", "G7qzLm2Xv9PrKd" if HARDENED else "pitwall")
SARA = ("intranet", "swebb", "T4k9wQeZb3LpMx" if HARDENED else "redbull01")

SEARCHES = ["hughes", "Tom", "khan", "aisha", "webb", "Sara", "rossi", "marco", "O'Neill", "D'Arcy",
            "union rep", "select team", "drop off", "Tom Hughes", "engineer -- pit", "", "a", "s"]

AUTOMATION = base64.b64encode(b"import platform;print(platform.python_version())").decode()
MARCO_WORK = [
    ("df -h /", 10), ("uptime 2>/dev/null || cat /proc/loadavg", 8), ("ls -la /opt", 8), ("tail -n 5 /etc/passwd", 4),
    ("ps aux 2>/dev/null | head -5 || ls /proc | head -5", 5), ("id && hostname", 5),
    ("python3 -c 'import flask; print(flask.__name__)'", 4),
    ("echo c3RhZ2luZz1mYWxzZQo= | base64 -d > /tmp/portal.env", 3),
    (f"python3 -c \"import base64;exec(base64.b64decode('{AUTOMATION}'))\"", 2),
    ("find / -xdev -perm -4000 -type f 2>/dev/null", 1),
]
SARA_WORK = [
    ("ls -l /opt/apex", 10), ("df -h /opt", 5), ("cat /opt/apex/report.py", 3), ("whoami", 4),
    ("python3 -c 'print(48000 * 3 + 12000)'", 4), ("du -sh /home/swebb", 4), ("cp /opt/apex/report.py ~/report-draft.py", 1),
    ("cp /opt/apex/customers.db ~/ 2>&1", 1),
]
REPORT = "/opt/pitreport /opt/apex/report.py"
QUICK_SUM = ("/opt/pitreport -c \"import sqlite3;print(sqlite3.connect('/opt/apex/customers.db')"
             ".execute('select count(*) from customers').fetchone())\"")

plan: list[tuple[float, object, tuple]] = []


def at(hour: float, action, *details) -> None:
    plan.append((hour, action, details))


def sign_in(user: str, password: str) -> None:
    requests.post(f"{PORTAL}/login", data={"username": user, "password": password}, headers=BROWSER, timeout=10)


def search(text: str) -> None:
    requests.get(f"{PORTAL}/directory", params={"q": text}, headers=BROWSER, timeout=10)


def ssh(where: tuple[str, str, str], commands: list[str], password: str | None = None) -> None:
    host, user, right = where
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        client.connect(host, username=user, password=password or right, look_for_keys=False,
                       allow_agent=False, timeout=15)
    except paramiko.AuthenticationException:
        return
    for command in commands:
        client.exec_command(command, timeout=60)[1].read()
        time.sleep(20 / SPEED)
    client.close()


def look_in(host: str, port: int) -> None:
    try:
        socket.create_connection((host, port), timeout=2).close()
    except OSError:
        pass


def plan_day() -> None:
    chance = random.Random(f"apex day {DAY}")  # every place draws the same day
    away = chance.random() < 0.15  # the admin is at a circuit, not at home
    forgetful = chance.choice(list(WEB_PASSWORDS)) if chance.random() < 0.3 else None

    for user, password in WEB_PASSWORDS.items():
        # Sara and Aisha work in the office, Tom at home, Marco wherever he is today.
        place = {"t.hughes": "home", "m.rossi": "roaming" if away else "home"}.get(user, "office")
        for visit in range(chance.randint(2, 5)):
            hour = chance.uniform(0.1, HOURS - 0.3)
            wrong = chance.randint(3, 7) if user == forgetful and visit == 0 else int(chance.random() < 0.1)
            for _ in range(wrong):
                if place == PLACE:
                    at(hour, sign_in, user, password[:-1])
                hour += chance.uniform(8, 40) / 3600
            if place == PLACE:
                at(hour, sign_in, user, password)
            for _ in range(chance.randint(1, 9)):
                hour += chance.uniform(5, 120) / 3600
                text = chance.choice(SEARCHES)
                if place == PLACE:
                    at(hour, search, text)

    def pick(work):
        return chance.choices([c for c, _ in work], [w for _, w in work], k=chance.randint(1, 4))

    for _ in range(chance.randint(3, 8)):
        hour, commands, slip = chance.uniform(0.1, HOURS - 0.3), pick(MARCO_WORK), chance.random() < 0.1
        if PLACE == ("roaming" if away else "home"):
            if slip:
                at(hour - 0.005, ssh, MARCO, [], "wrong-one")
            at(hour, ssh, MARCO, commands)
    for _ in range(chance.randint(6, 12)):
        hour, commands, slip = chance.uniform(0.1, HOURS - 0.3), pick(SARA_WORK), chance.random() < 0.1
        if not HARDENED and chance.random() < 0.5:
            commands.append(REPORT)
        if not HARDENED and chance.random() < 0.03:
            commands.append(QUICK_SUM)
        if PLACE == "office":
            if slip:
                at(hour - 0.005, ssh, SARA, [], "wrong-one")
            at(hour, ssh, SARA, commands)

    if PLACE == "monitor":  # a paid uptime service: web, secure web and SSH every 10 minutes
        for tick in range(HOURS * 6):
            for port in (80, 443, 22):
                at(tick / 6, look_in, "portal", port)


def main() -> None:
    plan_day()
    plan.sort(key=lambda item: item[0])
    time.sleep(5)  # stay up long enough for run_watched.sh to note this address
    start, running = time.time(), []
    for hour, action, details in plan:
        time.sleep(max(0.0, start + hour * 3600 / SPEED - time.time()))
        thread = threading.Thread(target=action, args=details)
        thread.start()
        running.append(thread)
    for thread in running:
        thread.join()
    print(f"{PLACE}: {len(plan)} actions done")


if __name__ == "__main__":
    main()
