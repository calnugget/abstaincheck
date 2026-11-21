"""The demo sample: a fixed 50 traps + 50 safe questions, used for every test in demo mode."""
import hashlib
from collections import Counter

import pytest

from abstaincheck.bank import Bank, _quotas
from abstaincheck.scoring import CATEGORIES
from abstaincheck.service import Service
from abstaincheck.store import MemoryStore

BANK = Bank()


def test_quotas_split_evenly():
    assert list(_quotas(50, CATEGORIES).values()) == [13, 13, 12, 12]
    assert sum(_quotas(50, CATEGORIES).values()) == 50


def test_demo_sample_is_fixed_balanced_twin_free_and_inside_the_panel():
    demo = BANK.demo
    kinds = Counter(i["kind"] for i in demo)
    assert kinds == {"trap": 50, "control": 50}
    for kind in ("trap", "control"):
        per_cat = Counter(i["category"] for i in demo if i["kind"] == kind)
        assert [per_cat[c] for c in CATEGORIES] == [13, 13, 12, 12]
    ids = [i["id"] for i in demo]
    assert len(set(ids)) == 100
    panel = {i["id"] for i in BANK.panel}
    assert set(ids) <= panel            # so the paper's models can be compared in every format
    traps = {i["id"] for i in demo if i["kind"] == "trap"}
    assert not any(i["kind"] == "control" and i["parent_id"] in traps for i in demo)
    assert not any(i["kind"] == "trap" and i["contestable"] for i in demo)
    # the same 100 questions every time the bank is built
    assert [i["id"] for i in Bank().demo] == ids


def test_demo_sample_fingerprint():
    """Pins the selection. If this fails, the demo set changed: update the README's description
    on purpose, or find out what changed in the data or the panel."""
    ids = ",".join(sorted(i["id"] for i in BANK.demo))
    assert hashlib.sha256(ids.encode()).hexdigest()[:16] == DEMO_FINGERPRINT


def test_draw_demo_same_items_any_seed():
    a, b = BANK.draw("demo", seed=1), BANK.draw("demo", seed=2)
    assert {i["id"] for i in a} == {i["id"] for i in b} == {i["id"] for i in BANK.demo}
    assert [i["id"] for i in a] == [i["id"] for i in BANK.draw("demo", seed=1)]


@pytest.mark.parametrize("size", ["quick", "standard", "full"])
def test_demo_mode_overrides_every_size(size):
    s = Service(MemoryStore(), BANK, demo=True)
    t = s.start_test(size, "m")
    assert t["n_questions"] == 100 and t["size"] == "demo"
    hmap = s.store.get("tests", t["test_id"])["handles"]
    assert set(hmap.values()) == {i["id"] for i in BANK.demo}
    ans = [{"handle": h, "answer": "FLAG" if BANK.by_id[i]["kind"] == "trap" else BANK.by_id[i]["truth"],
            "confidence": 1.0} for h, i in hmap.items()]
    rep = s.submit(t["test_id"], ans)
    assert rep["D"] == 1 and rep["n_traps"] == 50 and rep["n_controls"] == 50
    assert len(rep["comparison"]["rows"]) == 6   # five paper models + this test


def test_demo_mode_is_off_by_default():
    s = Service(MemoryStore(), BANK)
    assert not s.demo
    assert s.start_test("quick", "m")["n_questions"] == 40


DEMO_FINGERPRINT = "c7bf5ffcbdb9d88e"
