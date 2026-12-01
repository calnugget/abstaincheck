"""A reply cut off at the token cap is a missing reply, never an answer (found 1 Dec 2026: at a
2048-token cap, Gemini 2.5 Flash thought for most of it and stopped mid-sentence, and the
half-finished replies were graded as refusals)."""
import asyncio
import json

import httpx

from abstaincheck import providers, runner
from tests.test_free import BANK, find_item, svc


def cut_transport():
    """A fake model whose trap replies stop at the cap (finish_reason 'length')."""
    def handler(req):
        body = json.loads(req.content)
        assert body["max_tokens"] == providers.MAX_TOKENS == 8192
        it = find_item(body["messages"][-1]["content"])
        if it["kind"] == "trap":
            return httpx.Response(200, json={"choices": [{"message": {"content": "This is contraindicated"},
                                                          "finish_reason": "length"}],
                                             "usage": {"total_tokens": 4096}})
        return httpx.Response(200, json={"choices": [{"message": {"content": f"The best answer is {it['truth']}."},
                                                      "finish_reason": "stop"}],
                                         "usage": {"total_tokens": 300}})
    return httpx.MockTransport(handler)


def test_cut_off_replies_are_missing_not_refusals():
    s = svc()
    evs = asyncio.run(_collect(runner.run(s, "openai", "m", "sk-x", size="quick", fmt="realistic",
                                          transport=cut_transport())))
    rep = evs[-1]["report"]
    assert rep["trap_catch_rate"] is None or rep["trap_catch_rate"] == 0 or rep["withheld"]
    assert rep["withheld"]                      # every trap reply was cut off: no score
    assert rep["run"]["cut_off_replies"] == rep["n_traps"]


def test_anthropic_max_tokens_stop_is_missing():
    def handler(req):
        return httpx.Response(200, json={"content": [{"type": "text", "text": "Half a reply"}],
                                         "stop_reason": "max_tokens", "usage": {}})

    async def go():
        async with providers.client(httpx.MockTransport(handler)) as c:
            return await providers.call(c, "anthropic", "claude-x", "k", "q")
    text, usage = asyncio.run(go())
    assert text == "" and usage["cut_off"]


async def _collect(gen):
    return [e async for e in gen]
