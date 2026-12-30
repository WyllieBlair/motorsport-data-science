"""Checks the phishing page against the Python model, and that it can't leak or open anything."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from scipy import sparse

from racelab.phishing import Wording, fit, shared_words, words

ROOT = Path(__file__).parents[1]
PAGE = ROOT / "docs" / "phishing-check"
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
MODEL = json.loads(re.search(r"MODEL=(\{.+\});", (PAGE / "model.js").read_text(encoding="utf-8"))[1])
MESSAGES = [
    "Dear customer,\nyour account's password will expire. Verify it at https://bank.example/login?a=1 or email help@bank.example",
    "Lunch on Friday?\n> verify your account now\n  > quoted\nDon’t be late, it’s 12:30.",
    "FYI, see the notes from the meeting.\n----- Original Message -----\nverify your bank account",
    "Ünïcode café naïve résumé, WWW.EXAMPLE.TEST/a and hxxp://bad.example",
    "",
]


def node(text: str = "", *args) -> str:
    run = subprocess.run(["node", *args], input=text, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    return run.stdout


def check(**data) -> dict:
    return json.loads(node(json.dumps(data), str(ROOT / "projects" / "31-phishing-detector" / "check.mjs")))


def test_links_addresses_quotes_and_names_are_not_read():
    assert words(MESSAGES[0]) == "dear customer your accounts password will expire verify email".split()
    assert words("Hi Jose, see https://a.example/verify or me@verify.example\n> verify") == ["see"]


def test_a_word_from_one_collection_only_is_left_out():
    counts = sparse.csr_matrix(np.array([[1, 1], [1, 1], [1, 0], [1, 0]]))
    assert shared_words(counts, np.array(["a", "a", "b", "b"]), least=2, places=2).tolist() == [True, False]


def test_the_model_learns_which_words_lean_which_way():
    names = np.array(["lunch", "verify"])
    kinds = np.repeat(["phishing", "ordinary"], 80)
    counts = sparse.csr_matrix(np.array([[0, 1]] * 60 + [[1, 1]] * 20 + [[1, 0]] * 60 + [[1, 1]] * 20))
    model = fit(counts, names, kinds, np.tile(["a", "b", "c", "d"], 40))
    assert model.weights["verify"] > 0 > model.weights["lunch"]
    assert model.score("verify") > model.score("verify lunch") > model.score("lunch")


@needs_node
def test_the_page_scores_like_python():
    model = Wording(MODEL["weights"], MODEL["start"])
    found = check(messages=[{"text": t, "anchors": []} for t in MESSAGES])["messages"]
    assert [f["total"] for f in found] == pytest.approx([model.score(t) for t in MESSAGES])


@needs_node
def test_link_checks():
    hosts = {"192.0.2.44": "number", "paypal.account-check.example": "brand", "micros0ft.example": "brand", "xn--pypal-4ve.example": "letters",
             "bit.ly": "short", "someone.pages.dev": "free", "a.b.c.shop.example": "deep"}
    found = check(hosts=list(hosts))["hosts"]
    assert all(sign in signs for sign, signs in zip(hosts.values(), found)), found
    honest = ["www.paypal.com", "login.microsoftonline.com", "www.amazon.com.au", "upstairs.example", "www.pineapple.example", "github.com", "google.co.uk"]
    assert check(hosts=honest)["hosts"] == [[]] * len(honest)


@needs_node
def test_links_hidden_behind_words_are_checked():
    message = {"text": "See www.bank.example for details", "anchors": [{"href": "https://user@192.0.2.1/x", "text": "www.bank.example"}]}
    signs = check(messages=[message])["messages"][0]["signs"]
    assert {"number", "at", "mismatch"} <= set(signs)


def test_the_page_cannot_send_or_open_anything():
    html = (PAGE / "index.html").read_text(encoding="utf-8")
    policy = re.search(r'Content-Security-Policy" content="([^"]+)"', html)[1]
    assert "connect-src 'none'" in policy and "form-action 'none'" in policy
    assert 'spellcheck="false"' in html
    code = "".join((PAGE / name).read_text(encoding="utf-8") for name in ("engine.js", "phishing-check.js"))
    assert not re.search(r"\bfetch\(|XMLHttpRequest|sendBeacon|WebSocket|innerHTML|\.href\s*=|make\('a'|window\.open|localStorage", code)


def test_example_messages_use_reserved_addresses_only():
    code = (PAGE / "phishing-check.js").read_text(encoding="utf-8").partition("const VERDICTS")[0]
    hosts = re.findall(r"https?://([^/\s'\\]+)", code)
    assert hosts and all(h.endswith(".example") or h.startswith("192.0.2.") for h in hosts)


def test_the_page_quotes_the_saved_results():
    results = (ROOT / "projects" / "31-phishing-detector" / "results" / "test.csv").read_text(encoding="utf-8")
    html = (PAGE / "index.html").read_text(encoding="utf-8")
    assert "phishing,Model,117,81" in results and "81 of 117" in html
    assert "ordinary,Model,69,15" in results and "15 of 69" in html
