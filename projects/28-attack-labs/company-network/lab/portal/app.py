"""Apex Pit Systems staff portal.

A small internal web app for a fictional company. It runs in one of two modes,
chosen by the MODE environment variable:

  vuln      the original app, with the holes a real audit would find
  hardened  the same app after the fixes described in the project write-up

Nothing here is clever. The vulnerable version is deliberately ordinary: a
login that builds SQL by pasting strings together, and an employee search that
does the same. Those two mistakes are enough to walk into the rest of the
network, which is the point of the lab.
"""
import hashlib
import os
import sqlite3

from flask import Flask, jsonify, request

MODE = os.environ.get("MODE", "vuln")
DB = "/tmp/portal.db"

# username, full name, role, password. The password is what the person actually
# uses; the database stores a hash of it. Two of these people reuse their
# password for SSH elsewhere on the network, which is how the attack spreads.
STAFF = [
    ("t.hughes", "Tom Hughes", "viewer", "summer2023"),
    ("a.khan", "Aisha Khan", "engineer", "Falcon99"),
    ("s.webb", "Sara Webb", "engineer", "redbull01"),
    ("m.rossi", "Marco Rossi", "admin", "pitwall"),
]

app = Flask(__name__)


def hash_password(password: str, username: str) -> str:
    """md5 in the vulnerable build; a salted, slow hash once hardened."""
    if MODE == "hardened":
        return "pbkdf2$" + hashlib.pbkdf2_hmac(
            "sha256", password.encode(), username.encode(), 200_000
        ).hex()
    return hashlib.md5(password.encode()).hexdigest()


def init_db() -> None:
    con = sqlite3.connect(DB)
    con.execute("DROP TABLE IF EXISTS employees")
    con.execute(
        "CREATE TABLE employees (username TEXT, fullname TEXT, role TEXT, secret TEXT)"
    )
    con.executemany(
        "INSERT INTO employees VALUES (?, ?, ?, ?)",
        [(u, f, r, hash_password(p, u)) for u, f, r, p in STAFF],
    )
    con.commit()
    con.close()


@app.get("/")
def index():
    return (
        "<h1>Apex Pit Systems &mdash; staff portal</h1>"
        "<p>POST /login with username and password. GET /directory?q=name to search staff.</p>"
    )


@app.post("/login")
def login():
    username = request.form.get("username", "")
    password = request.form.get("password", "")
    con = sqlite3.connect(DB)
    try:
        if MODE == "hardened":
            cur = con.execute(
                "SELECT username, role FROM employees WHERE username = ? AND secret = ?",
                (username, hash_password(password, username)),
            )
        else:
            # Vulnerable: both values are pasted straight into the query, so
            # a password of  ' OR '1'='1  logs in as the first employee.
            query = (
                "SELECT username, role FROM employees WHERE username = '%s' "
                "AND secret = '%s'" % (username, hashlib.md5(password.encode()).hexdigest())
            )
            cur = con.execute(query)
        rows = cur.fetchall()
    except sqlite3.Error as exc:
        return jsonify(error=str(exc)), 400
    finally:
        con.close()
    if rows:
        return jsonify(ok=True, username=rows[0][0], role=rows[0][1])
    return jsonify(ok=False), 401


@app.get("/directory")
def directory():
    q = request.args.get("q", "")
    con = sqlite3.connect(DB)
    try:
        if MODE == "hardened":
            cur = con.execute(
                "SELECT username, fullname, role FROM employees WHERE fullname LIKE ?",
                ("%" + q + "%",),
            )
        else:
            # Vulnerable: the search term is pasted into the query, so a UNION
            # can read any column of any table, including the password hashes.
            query = (
                "SELECT username, fullname, role FROM employees "
                "WHERE fullname LIKE '%%%s%%'" % q
            )
            cur = con.execute(query)
        rows = cur.fetchall()
    except sqlite3.Error as exc:
        return jsonify(error=str(exc)), 400
    finally:
        con.close()
    return jsonify(results=[list(r) for r in rows])


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=80)
