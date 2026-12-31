"""A tiny TCP connect scanner, so the lab needs no extra tools.

It reports which of a few common ports answer on each host. Run from the
attacker container, it shows what the outside of the company can see: the
portal, and nothing of the internal server.
"""
import socket
import sys

PORTS = {22: "ssh", 80: "http", 443: "https", 3306: "mysql", 5432: "postgres"}


def scan(host: str, timeout: float = 1.0) -> list[int]:
    open_ports = []
    for port in PORTS:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        try:
            if s.connect_ex((host, port)) == 0:
                open_ports.append(port)
        except OSError:
            pass
        finally:
            s.close()
    return open_ports


if __name__ == "__main__":
    for host in sys.argv[1:]:
        try:
            socket.gethostbyname(host)
        except OSError:
            print(f"{host:12} no route (not visible from here)")
            continue
        found = scan(host)
        if found:
            print(f"{host:12} " + ", ".join(f"{p}/{PORTS[p]}" for p in found))
        else:
            print(f"{host:12} no open ports answered")
