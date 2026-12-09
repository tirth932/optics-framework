"""How ``--split`` hands out cases before every device has opened its suite."""

from collections import Counter, defaultdict, deque
from unittest.mock import Mock

from optics_framework.helper import device_pool
from optics_framework.helper.device_pool import Answer, _Device, _Pool


def _pool(cases: list[str]) -> _Pool:
    pool = _Pool.__new__(_Pool)
    pool.split = True
    pool.stopping = 0
    pool.queue = deque(cases)
    pool.attempt_of = {}
    pool.attempts = defaultdict(Counter)
    pool.stopped = {}
    pool.waiting = deque()
    pool.devices = {}
    return pool


def _device(name: str, started_at: float = 0.0) -> _Device:
    return _Device(name, process=Mock(), link=Mock(), stops=Mock(), started_at=started_at)


def test_a_device_that_already_ran_waits_while_a_sibling_has_not_yet_taken_a_case(monkeypatch):
    now = {"t": 1_000.0}
    monkeypatch.setattr(device_pool.time, "monotonic", lambda: now["t"])
    pool = _pool(["Case 1", "Case 2", "Case 3", "Case 4"])
    ph1, ph2 = _device("PH1", started_at=now["t"]), _device("PH2", started_at=now["t"])
    pool.devices = {ph1.link: ph1, ph2.link: ph2}

    first = pool._answer(ph1)
    assert first == (Answer.RUN, "Case 1")
    assert ph1.cases_taken == 1
    # PH1 must not drain the queue before PH2's first TAKE: that would leave PH2 with DONE and no suite.
    assert pool._answer(ph1) is None
    assert list(pool.queue) == ["Case 2", "Case 3", "Case 4"]

    assert pool._answer(ph2) == (Answer.RUN, "Case 2")
    assert pool._answer(ph1) == (Answer.RUN, "Case 3")


def test_a_stopped_sibling_no_longer_holds_back_first_cases(monkeypatch):
    now = {"t": 1_000.0}
    monkeypatch.setattr(device_pool.time, "monotonic", lambda: now["t"])
    pool = _pool(["Case 1", "Case 2"])
    ph1, ph2 = _device("PH1", started_at=now["t"]), _device("PH2", started_at=now["t"])
    pool.devices = {ph1.link: ph1, ph2.link: ph2}
    assert pool._answer(ph1) == (Answer.RUN, "Case 1")
    pool.stopped["PH2"] = ("suite setup failed", "E0201")

    assert pool._answer(ph1) == (Answer.RUN, "Case 2")


def test_a_sibling_past_the_first_take_wait_no_longer_holds_back_cases(monkeypatch):
    now = {"t": 1_000.0}
    monkeypatch.setattr(device_pool.time, "monotonic", lambda: now["t"])
    pool = _pool(["Case 1", "Case 2"])
    ph1, ph2 = _device("PH1", started_at=now["t"]), _device("PH2", started_at=now["t"])
    pool.devices = {ph1.link: ph1, ph2.link: ph2}

    assert pool._answer(ph1) == (Answer.RUN, "Case 1")
    assert pool._answer(ph1) is None

    now["t"] = 1_000.0 + device_pool._FIRST_TAKE_WAIT_S
    assert pool._answer(ph1) == (Answer.RUN, "Case 2")
