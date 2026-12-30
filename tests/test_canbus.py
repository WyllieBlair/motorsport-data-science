import numpy as np

from racelab.canbus import BYTES, mark_attack, matches, read_log


def write(tmp_path, *lines):
    path = tmp_path / "log.txt"
    path.write_text("\n".join(lines), encoding="ascii")
    return path


def test_reads_messages_and_pads_short_ones(tmp_path):
    log = read_log(write(tmp_path, "(1569510697.667343) can0 5E1#893FE0070A000080", "broken line", "(1569510698.667343) can0 0D0#01FF"))
    assert log["Id"].tolist() == [0x5E1, 0x0D0]
    assert np.isclose(log["Time"].iloc[1], 1)
    assert log[BYTES].iloc[0].tolist() == [0x89, 0x3F, 0xE0, 0x07, 0x0A, 0, 0, 0x80]
    assert log[BYTES].iloc[1].tolist() == [1, 255, 0, 0, 0, 0, 0, 0]
    assert not log["Attack"].any()


def test_reads_labels_when_the_recording_has_them(tmp_path):
    log = read_log(write(tmp_path, "(1.0) can0 5E1#00 0", "(2.0) can0 5E1#01 1"))
    assert log["Attack"].tolist() == [False, True]


def test_only_the_injected_messages_are_marked(tmp_path):
    log = read_log(write(tmp_path, "(0.0) can0 0D0#00FF", "(1.0) can0 0D0#00FF", "(1.1) can0 0D0#0012", "(1.2) can0 111#00FF", "(3.0) can0 0D0#0AFF"))
    pattern = "XXFFXXXXXXXXXXXX"
    assert matches(log, pattern).tolist() == [True, True, False, True, True]
    assert mark_attack(log, 0x0D0, pattern, 0.5, 2)["Attack"].tolist() == [False, True, False, False, False]
    assert mark_attack(log, None, pattern, 0.5, 2)["Attack"].tolist() == [False, True, False, True, False]
