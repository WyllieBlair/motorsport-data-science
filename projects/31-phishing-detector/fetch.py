"""Download the emails and links into data/. About 480 MB, so it takes a few minutes. All are CC BY 4.0 except where noted.

The files contain real scams. Don't open the links in them.
"""

import urllib.request
import zipfile
from pathlib import Path

DATA = Path(__file__).parent / "data"
ZENODO = "https://zenodo.org/api/records/{}/files/{}/content"
FILES = {
    "curated": (8339691, ["Enron.csv", "SpamAssasin.csv", "CEAS_08.csv", "TREC_05.csv", "TREC_06.csv", "TREC_07.csv", "Ling.csv",
                          "Nazario.csv", "Nigerian_Fraud.csv"]),  # training
    "plens": (23579138, ["PhishPLENS.zip"]),  # test: real emails, 2021 to 2026
    "made-up": (25444729, ["Phishing_validation_emails_v4.csv", "phishing_v4_metadata.csv"]),  # test: written by a program
    "ai": (25526721, ["Claude.csv"]),  # test: phishing written by an AI
    "hosts": (24301295, ["iscx_compphish.csv", "phishstorm_compphish.csv"]),  # link test, under their publishers' terms
}


def download(url: str, path: Path) -> None:
    if path.exists():
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})) as source, part.open("wb") as out:
        while block := source.read(1 << 20):
            out.write(block)
    part.rename(path)
    print(path.relative_to(DATA))


if __name__ == "__main__":
    for folder, (record, names) in FILES.items():
        for name in names:
            download(ZENODO.format(record, name), DATA / folder / name)
    download("https://archive.ics.uci.edu/static/public/967/data.csv", DATA / "hosts" / "phiusiil.csv")
    with zipfile.ZipFile(DATA / "plens" / "PhishPLENS.zip") as archive:
        archive.extractall(DATA / "plens")
