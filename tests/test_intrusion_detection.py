"""The company network lab (project 28) catches its own attack.

These checks read days already recorded in the lab and committed under
projects/28-attack-labs/company-network/detection/days/. They do not run Docker,
so they are fast and need no network. Running the lab again to record fresh days
needs Docker and is done with company-network/run_watched.sh.
"""
import sys
from pathlib import Path

import pytest

DETECTION = Path(__file__).parents[1] / "projects/28-attack-labs/company-network/detection"
pytest.importorskip("sigma", reason="pip install pysigma pysigma-backend-sqlite")

# Other projects have a detect.py and a score.py too, so load these two and then step aside.
NAMES = ("detect", "score")
others = {name: sys.modules.pop(name) for name in NAMES if name in sys.modules}
sys.path.insert(0, str(DETECTION))
from detect import find_alerts, load_day  # noqa: E402
from score import STEPS, score_day  # noqa: E402

sys.path.remove(str(DETECTION))
for name in NAMES:
    del sys.modules[name]
sys.modules.update(others)

DAYS = sorted(DETECTION.glob("days/*.json.gz"))
ATTACK = [d for d in DAYS if d.name.startswith("hit-")]
QUIET_VULN = [d for d in DAYS if d.name.startswith("clean-")]


def results(path):
    return score_day(load_day(path))


def test_there_are_recorded_days():
    assert ATTACK and QUIET_VULN


@pytest.mark.parametrize("path", ATTACK, ids=lambda p: p.name)
def test_every_attack_step_that_leaves_a_trace_is_caught(path):
    day = results(path)
    assert day["reached_data"]
    # Two steps leave no trace here: offline cracking, and reconnaissance that
    # looks like ordinary work. Every other step must raise at least one alert.
    invisible = {"crack", "look"}
    missed = [s for s, rules in day["steps"].items() if not rules and s not in invisible]
    assert not missed, f"{path.name}: no alert for {missed}"


@pytest.mark.parametrize("path", ATTACK, ids=lambda p: p.name)
def test_the_database_theft_itself_is_always_flagged_critical(path):
    alerts = find_alerts(load_day(path))
    assert any(a["rule"] == "customer_database_read" and a["level"] == "critical" for a in alerts)


@pytest.mark.parametrize("path", QUIET_VULN, ids=lambda p: p.name)
def test_a_quiet_day_is_never_mistaken_for_a_breach(path):
    # False alarms are expected and measured in the write-up, but no quiet day
    # may look like the customer list was actually stolen.
    day = results(path)
    assert not day["reached_data"]
    stolen = [r for r, _ in day["false_alarms"] if r == "customer_database_read"]
    # The only quiet-day database reads come from an engineer misusing the SUID
    # report tool; that is the documented false positive, at most once a day.
    assert len(stolen) <= 1


def test_hardening_removes_the_high_and_critical_false_alarms():
    quiet_hardened = [d for d in DAYS if d.name.startswith("hclean-")]
    assert quiet_hardened
    for path in quiet_hardened:
        loud = [r for r, level in results(path)["false_alarms"] if level in ("high", "critical")]
        assert not loud, f"{path.name}: {loud}"
