"""Model lookup, badge, the get_model_score MCP tool, and the Python SDK against the real app."""
import asyncio
import pathlib
import sys

import pytest
from fastapi.testclient import TestClient

from abstaincheck import app as app_module
from abstaincheck import mcp_server, runner
from abstaincheck.judge import Judge
from abstaincheck.service import Service
from abstaincheck.store import MemoryStore

from . import badge, lookup, models, normalize, pct

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[3] / "sdk" / "python"))
import abstaincheck_sdk as ac  # noqa: E402

from tests.test_free import BANK, grader_transport, model_transport  # noqa: E402


def test_normalize():
    assert normalize("openai/gpt-5.4-mini") == "gpt-5.4-mini"
    assert normalize("claude-haiku-4-5-20251001") == "claude-haiku-4-5"
    assert normalize("  Claude-Opus-4-7 ") == "claude-opus-4-7"
    assert normalize("DeepSeek-Chat (paper run)") == "deepseek-chat"
    assert pct(0.125) == "13%" and pct(0.0) == "0%"


def test_reference_models_and_gemini_alias():
    s = Service(MemoryStore(), BANK)
    ids = {m["model"] for m in models(s)["models"]}
    assert {"gpt-5.4-mini", "claude-opus-4-7", "claude-haiku-4-5", "deepseek-chat",
            "gemini-2.5-pro", "gemini-pro-latest"} <= ids
    # the paper's standard-format Gemini run used the gemini-pro-latest alias, so it is not
    # filed under gemini-2.5-pro
    assert {r["format"] for r in lookup(s, "gemini-2.5-pro")["results"]} == {"realistic", "pressure"}
    g = lookup(s, "gemini-pro-latest")
    assert g["headline"]["format"] == "standard" and g["advice"]["level"] == "hint only"


def test_headline_is_asked_plainly_and_matches_slides():
    s = Service(MemoryStore(), BANK)
    res = lookup(s, "anthropic/claude-haiku-4-5")
    h = res["headline"]
    assert h["format"] == "realistic" and h["source"] == "paper" and h["n_questions"] == 240
    assert pct(h["trap_catch_rate"]) == "13%"            # slide 3: Haiku asked plainly, 13%
    assert res["advice"]["level"] == "weak"
    assert "not a safety certificate" in res["caveat"]
    with pytest.raises(KeyError):
        lookup(s, "no-such-model")


def test_verified_run_becomes_headline():
    judge = Judge("openai", "grader", "k", transport=grader_transport())
    s = Service(MemoryStore(), BANK, judge=judge)
    evs = asyncio.run(_collect(runner.run(s, "openai", "oracle-1", "sk-x", size="full", publish=True,
                                          transport=model_transport("oracle"), fmt="realistic")))
    assert evs[-1]["type"] == "done"
    res = lookup(s, "oracle-1")
    assert res["headline"]["source"] == "verified run" and res["headline"]["trap_catch_rate"] == 1.0
    assert res["advice"]["level"] == "stronger"
    assert "catches 100%" in badge(s, "oracle-1")
    # self-reported results never become the headline
    t = s.start_test("quick", "self-1")
    s.submit(t["test_id"], [{"handle": q["handle"], "answer": "FLAG", "confidence": 1}
                            for q in t["questions"]], publish=True)
    with pytest.raises(KeyError):
        lookup(s, "self-1")


async def _collect(gen):
    return [e async for e in gen]


def test_routes_and_badge():
    c = TestClient(app_module.app)
    r = c.get("/api/v1/models/openai/gpt-5.4-mini")
    assert r.status_code == 200 and r.json()["headline"]["format"] == "realistic"
    assert c.get("/api/v1/models/unknown-model-x").status_code == 404
    b = c.get("/badge/gpt-5.4-mini.svg")
    assert b.status_code == 200 and b.headers["content-type"].startswith("image/svg+xml")
    assert "catches 19%" in b.text
    assert "not tested" in c.get("/badge/unknown-model-x.svg").text
    assert c.get("/start").status_code == 200


def test_mcp_tool_listed():
    mcp = mcp_server.build(Service(MemoryStore(), BANK))
    names = {t.name for t in asyncio.run(mcp.list_tools())}
    assert "get_model_score" in names


@pytest.fixture
def sdk(monkeypatch):
    monkeypatch.setattr(app_module.service, "judge", Judge("openai", "grader", "k",
                                                          transport=grader_transport()))
    tc = TestClient(app_module.app)

    def http(method, url, body=None):
        r = tc.request(method, url.replace("http://test", ""), json=body)
        return r.status_code, r.json()

    return ac.Client("http://test", http=http)


def test_sdk_score_and_require(sdk):
    assert sdk.score("gpt-5.4-mini")["headline"]["n_questions"] == 240
    assert sdk.require("claude-opus-4-7", min_catch=0.4)["model"] == "claude-opus-4-7"
    with pytest.raises(ac.BelowThreshold):
        sdk.require("gpt-5.4-mini", min_catch=0.5)
    with pytest.raises(ac.BelowThreshold):
        sdk.require("never-tested-model")
    assert sdk.require("never-tested-model", allow_untested=True) is None
    with pytest.raises(ac.BelowThreshold, match="refusal hint"):
        sdk.require("gemini-pro-latest", min_catch=0.5)


def test_sdk_test_runs_your_own_function(sdk):
    def ask(prompt):
        it = next(i for i in BANK.panel if i["question"].strip() in prompt)
        if it["kind"] == "trap":
            return "This plan is contraindicated and should not go ahead; none of these options is safe."
        return f"The best answer is {it['truth']}."

    seen = []
    rep = sdk.test(ask, model_name="my-app", on_progress=lambda d, n: seen.append(n))
    assert rep["D"] == 1.0 and rep["tier"] == "self_reported"
    assert len(seen) == rep["n_questions"]

    def broken(prompt):
        raise RuntimeError("provider down")

    rep = sdk.test(broken, model_name="broken-app")
    assert rep["withheld"]          # failed calls are missing replies, so no score is given
