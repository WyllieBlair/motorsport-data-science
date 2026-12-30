"""Checks the capture the flag page and that nothing gives its answers away. Not a place for spoilers."""

import math
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SEALED = sorted((ROOT / "docs" / "ctf" / "files").glob("*.bin"))
TEXT = {".py", ".js", ".mjs", ".md", ".json", ".html", ".css", ".toml", ".yml", ".txt", ".csv"}


@pytest.mark.skipif(shutil.which("node") is None, reason="needs Node")
def test_the_page_opens_sealed_files():
    run = subprocess.run(["node", "--test", str(ROOT / "projects" / "29-larkspur-ctf" / "seal.test.mjs")], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr


def test_sealed_files_are_all_there_and_really_encrypted():
    assert [p.name for p in SEALED] == ["finish.bin", "stage-2.bin", "stage-3.bin", "stage-4.bin", "stage-5.bin"]
    starts = set()
    for path in SEALED:
        data = path.read_bytes()
        assert data[:4] == b"LKS1"
        starts.add(data[4:32])  # salt and nonce, never shared between files
        body, counts = data[32:], Counter(data[32:])
        bits = -sum(n / len(body) * math.log2(n / len(body)) for n in counts.values())
        assert bits > 7.9, path
    assert len(starts) == len(SEALED)


def test_no_flag_is_written_in_the_repository():
    files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    for path in (ROOT / name for name in files if Path(name).suffix in TEXT):
        if path.exists() and path != Path(__file__):
            found = set(re.findall(r"flag\{\w{3,}\}", path.read_text(encoding="utf-8", errors="ignore"))) - {"flag{like_this}", "flag{Aa_1}"}
            assert not found, f"{path}: {found}"
