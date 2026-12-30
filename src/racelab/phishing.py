"""Read public email collections and score how much a message's wording looks like phishing."""

import csv
import email
import email.policy
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import normalize

# Enron and TREC 2005 share the same mailboxes, so they count as one place a word can come from.
ORDINARY = {"Enron": "enron", "TREC_05": "enron", "TREC_06": "trec06", "TREC_07": "trec07",
            "SpamAssasin": "spamassassin", "CEAS_08": "ceas", "Ling": "ling"}
FRAUD = {"Nazario": "nazario", "Nigerian_Fraud": "nigerian"}
LINK = re.compile(r"(?:https?://|hxxps?://|www\.)[^\s<>\"']+", re.I)
ADDRESS = re.compile(r"\S+@\S+")
WORD = re.compile(r"[a-z]{3,20}")
# What is left of links and mail headers in these collections. They say where a message was stored, not what it says.
LEFTOVERS = set("http https www com net org html htm php edu gov cgi asp nbsp font td tr br href img src re fw fwd cc bcc "
                "subject sent wrote mailto utf iso ascii mime charset plain pgp sha".split())
# Names say whose inbox a collection came from. "Jose" is the owner of the main phishing collection, so it looked like a sign of phishing.
NAMES = set("jose nazario monkey james john robert michael david william richard joseph thomas chris christopher charles daniel matthew "
            "anthony steven steve paul andrew andy joshua kenneth ken kevin brian george edward ron ronald tim timothy jason jeff "
            "jeffrey ryan gary eric stephen larry justin scott brandon ben benjamin samuel sam gregory greg patrick jack peter "
            "henry adam nathan mike dave jim joe bob tom dan matt alex martin simon mary patricia jennifer linda elizabeth barbara susan "
            "jessica sarah karen lisa nancy betty sandra ashley emily kim donna michelle carol amanda melissa deborah stephanie rebecca "
            "laura helen anna maria jane julie robin kate vince kaminski".split())
LEFT_OUT = LEFTOVERS | NAMES


def words(text: str) -> list[str]:
    """The words of a message, without its links, addresses, numbers or quoted replies. The page has a copy of this."""
    text = re.split(r"-{2,} ?(?:original message|forwarded by)", str(text), maxsplit=1, flags=re.I)[0]
    text = "\n".join(line for line in text.split("\n") if not line.lstrip(" \t").startswith(">"))
    text = ADDRESS.sub(" ", LINK.sub(" ", text)).lower().replace("’", "").replace("'", "")
    return [w for w in WORD.findall(text) if w not in LEFT_OUT]


def load_curated(folder: Path) -> pd.DataFrame:
    """Phishing and advance-fee fraud against ordinary mail. Spam is kept apart, as its labels don't say what kind it is."""
    csv.field_size_limit(10**9)
    parts = []
    for name, source in {**ORDINARY, **FRAUD}.items():
        data = pd.read_csv(folder / f"{name}.csv", lineterminator="\n", low_memory=False, encoding_errors="replace")
        data.columns = data.columns.str.strip()
        kind = "phishing" if name in FRAUD else data["label"].map({0: "ordinary", 1: "spam"})
        year = data["date"].astype(str).str.extract(r"\b((?:19|20)\d\d)\b")[0].astype(float) if "date" in data else np.nan
        parts.append(pd.DataFrame({"text": data["subject"].fillna("").astype(str) + "\n" + data["body"].fillna("").astype(str),
                                   "kind": kind, "source": source, "year": year}))
    return pd.concat(parts, ignore_index=True)


class Visible(HTMLParser):
    """The text a reader would see in an HTML email, and where its links go."""

    def __init__(self):
        super().__init__()
        self.text, self.hidden, self.links, self.link = [], 0, [], None

    def handle_starttag(self, tag, attrs):
        self.hidden += tag in ("style", "script", "title")
        self.text.append(" ")
        if tag == "a":
            self.link = {"href": dict(attrs).get("href") or "", "text": ""}
            self.links.append(self.link)

    def handle_endtag(self, tag):
        self.hidden -= tag in ("style", "script", "title") and self.hidden > 0
        if tag == "a":
            self.link = None

    def handle_data(self, data):
        if not self.hidden:
            self.text.append(data)
            if self.link:
                self.link["text"] += data


def read_eml(path: Path) -> tuple[str, list[dict], float]:
    """Subject and visible text of a saved email, the links behind its words, and the year it was sent."""
    message = email.message_from_bytes(path.read_bytes(), policy=email.policy.compat32)
    subject = str(email.header.make_header(email.header.decode_header(message.get("Subject", ""))))
    plain, html = [], []
    for part in message.walk():
        if part.get_content_type() in ("text/plain", "text/html") and not part.get_filename():
            raw = part.get_payload(decode=True) or b""
            try:
                text = raw.decode(part.get_content_charset() or "utf-8", "replace")
            except LookupError:
                text = raw.decode("utf-8", "replace")
            (plain if part.get_content_type() == "text/plain" else html).append(text)
    body, reader = "\n".join(plain), Visible()
    reader.feed("\n".join(html))
    if len(body.split()) < 5:
        body = "".join(reader.text)
    year = re.search(r"\b(20\d\d)\b", str(message.get("Date")))
    return f"{subject}\n{body}", reader.links, float(year[1]) if year else np.nan


def load_plens(folder: Path) -> pd.DataFrame:
    """The English emails of PhishPLENS: real mail to a Polish university and private inboxes, 2021 to 2026."""
    rows = []
    for group in ("university", "private"):
        labels = pd.read_csv(folder / group / f"labels_{group}.csv")
        for name, kind in labels.loc[labels["language"] == "en", ["file", "classification"]].itertuples(index=False):
            text, links, year = read_eml(folder / group / "EN" / name)
            rows.append((text, links, {"ham": "ordinary"}.get(kind, kind), group, year))
    return pd.DataFrame(rows, columns=["text", "anchors", "kind", "source", "year"])


def without_copies(data: pd.DataFrame) -> pd.DataFrame:
    """Drop blank messages and repeats: the same first 40 words, whatever the names, links and numbers."""
    start = data["text"].map(lambda t: " ".join(words(t)[:40]))
    return data[(start.str.count(" ") >= 4) & ~start.duplicated()].reset_index(drop=True)


def shared_words(counts: sparse.csr_matrix, sources: np.ndarray, least: int = 20, places: int = 3) -> np.ndarray:
    """Which words are in enough messages from enough separate collections, so none is the mark of just one."""
    often = [np.bincount(counts[sources == s].indices, minlength=counts.shape[1]) >= least for s in np.unique(sources)]
    return np.sum(often, axis=0) >= places


def balance(phishing: np.ndarray, sources: np.ndarray) -> np.ndarray:
    """Weights that give both classes the same say, and every collection within a class too."""
    weights = np.ones(len(phishing))
    for kind in (True, False):
        names = np.unique(sources[phishing == kind])
        for name in names:
            these = (phishing == kind) & (sources == name)
            weights[these] = len(phishing) / 2 / len(names) / these.sum()
    return weights


@dataclass
class Wording:
    """A weight for every word. A message scores the sum of its words' weights, over the square root of how many it has."""

    weights: dict[str, float]
    start: float

    def score(self, text: str) -> float:
        known = [self.weights[w] for w in set(words(text)) if w in self.weights]
        return self.start + sum(known) / max(len(known), 1) ** 0.5


def fit(counts: sparse.csr_matrix, names: np.ndarray, kinds: np.ndarray, sources: np.ndarray, alpha: float = 1 / 3) -> Wording:
    """Learn the weights, twice. Mail labelled spam holds many scams too, so the first pass finds those and the second leaves them out."""
    sure = kinds != "spam"
    first = learn(counts[sure], names, kinds[sure] == "phishing", sources[sure], alpha)
    keep = np.array([n in first.weights for n in names])
    known = normalize(counts[:, keep].astype(float))
    use = sure | (first.start + known @ np.array([first.weights[n] for n in names[keep]]) < 0)
    return learn(counts[use], names, kinds[use] == "phishing", sources[use], alpha)


def learn(counts: sparse.csr_matrix, names: np.ndarray, phishing: np.ndarray, sources: np.ndarray, alpha: float) -> Wording:
    keep = shared_words(counts, sources)
    model = LogisticRegression(alpha=alpha, max_iter=300)
    model.fit(normalize(counts[:, keep].astype(float)), phishing, sample_weight=balance(phishing, sources))
    return Wording(dict(zip(names[keep], model.coef_[0])), float(model.intercept_[0]))
