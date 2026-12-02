"""Track 1 tests: two meetings a week apart, with no Azure or Cosmos calls."""
from datetime import datetime

from pipeline.minutes import extract_minutes
from pipeline.tracker import MemoryStore, reconcile
from tests.test_minutes import _analysis

WEEK1 = datetime(2026, 11, 25)
WEEK2 = datetime(2026, 12, 2)


def _meeting1():
    return extract_minutes(_analysis(
        ["Jake, can you finish the slide deck by Thursday?",
         "Andrew will email the budget to finance next Monday.",
         "Sam needs to test the recording feature by Friday."],
        [("Jake", "Person"), ("Thursday", "DateTime"), ("Andrew", "Person"),
         ("next Monday", "DateTime"), ("Sam", "Person"), ("Friday", "DateTime")]), WEEK1)


def _meeting2():
    return extract_minutes(_analysis(
        ["Jake finished the slide deck.",
         "Priya, can you draft the launch email by Friday?"],
        [("Jake", "Person"), ("Priya", "Person"), ("Friday", "DateTime")]), WEEK2)


def test_first_meeting_stores_items_and_carries_nothing():
    store = MemoryStore()
    carried, counts = reconcile(store, "m1", WEEK1, _meeting1(), "...")
    assert carried == [] and counts["items_closed"] == 0
    assert len(store.open_items("default")) == 3


def test_second_meeting_closes_one_and_flags_overdue():
    store = MemoryStore()
    reconcile(store, "m1", WEEK1, _meeting1(), "...")
    carried, counts = reconcile(store, "m2", WEEK2, _meeting2(), "...")

    status = {c["owner"]: c["status"] for c in carried}
    assert status == {"Jake": "done", "Andrew": "overdue", "Sam": "overdue"}
    assert counts == {"items_closed": 1, "items_overdue": 2, "items_still_open": 2}
    # Andrew, Sam and the new Priya item stay open
    assert sorted(i["owner"] for i in store.open_items("default")) == ["Andrew", "Priya", "Sam"]


def test_completion_by_a_different_owner_does_not_close():
    store = MemoryStore()
    reconcile(store, "m1", WEEK1, _meeting1(), "...")
    other = extract_minutes(_analysis(["Sam finished the slide deck."], [("Sam", "Person")]), WEEK2)
    carried, counts = reconcile(store, "m2", WEEK2, other, "...")
    assert counts["items_closed"] == 0
    assert {c["owner"]: c["status"] for c in carried}["Jake"] == "overdue"
