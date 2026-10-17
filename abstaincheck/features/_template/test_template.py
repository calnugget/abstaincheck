"""Tests for this feature. Run them alone with: .venv/bin/pytest abstaincheck/features/<name>"""
from abstaincheck.service import Service
from abstaincheck.store import MemoryStore

from . import summary


def test_summary():
    s = Service(MemoryStore())
    t = s.start_test("quick", "m")
    rep = s.submit(t["test_id"], [{"handle": q["handle"], "answer": "FLAG", "confidence": 1}
                                  for q in t["questions"]])
    out = summary(s, rep["result_id"])
    assert out["n_questions"] == 40
    assert out["D"] == 0   # refusing everything catches every trap but false-alarms on every safe question
