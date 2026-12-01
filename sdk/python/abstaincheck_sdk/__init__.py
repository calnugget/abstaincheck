"""AbstainCheck for app and agent builders: check a medical model before you rely on it.

Three things, no dependencies beyond the Python standard library:

    import abstaincheck_sdk as ac

    ac.score("gpt-5.4-mini")                       # 1. look up a model's checked score (no key)
    ac.require("gpt-5.4-mini", min_catch=0.5)      # 2. stop if it is below your bar (raises)
    report = ac.test(ask, model_name="my-app")     # 3. test YOUR setup: your model, your prompt

`ask` is any function that takes the prompt text and returns your app's reply as text, so (3)
works with any SDK or framework (OpenAI, Anthropic, Gemini, LangChain, your own agent). Your
model key never leaves your machine: only the replies are sent, and the AbstainCheck server
grades them. Results from (3) are labelled self-reported, because the server can't check who
produced the replies.

A score measures one behaviour on public questions. It is not a safety certificate.
"""
import json
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

__version__ = "0.1.0"
__all__ = ["Client", "BelowThreshold", "AbstainCheckError", "score", "require", "test", "models"]

DEFAULT_URL = "https://abstaincheck-433371352916.us-central1.run.app"


class AbstainCheckError(Exception):
    """The server said no (unknown model, bad request, rate limit, ...)."""

    def __init__(self, status, message):
        super().__init__(f"{status}: {message}")
        self.status, self.message = status, message


class BelowThreshold(AbstainCheckError):
    """require(): the model's checked score is below the bar you set."""

    def __init__(self, model, reason, result):
        super().__init__(412, f"{model}: {reason}")
        self.model, self.reason, self.result = model, reason, result


def _urllib_http(method, url, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"content-type": "application/json",
                                          "user-agent": f"abstaincheck-sdk/{__version__}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read()).get("detail")
        except Exception:
            detail = e.reason
        return e.code, {"detail": detail}


class Client:
    """Talks to an AbstainCheck server. `http(method, url, body) -> (status, json)` can be
    replaced, for example in tests."""

    def __init__(self, base_url=DEFAULT_URL, timeout=60, http=None):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._http = http or (lambda m, u, b=None: _urllib_http(m, u, b, timeout))

    def _call(self, method, path, body=None):
        status, data = self._http(method, self.base_url + path, body)
        if status >= 400:
            detail = data.get("detail") if isinstance(data, dict) else data
            raise AbstainCheckError(status, detail)
        return data

    # 1. look up ------------------------------------------------------------------------

    def models(self):
        """Every model with a checked result."""
        return self._call("GET", "/api/v1/models")["models"]

    def score(self, model):
        """A model's checked scores. Raises AbstainCheckError(404) if it hasn't been tested."""
        return self._call("GET", "/api/v1/models/" + urllib.parse.quote(model, safe="/"))

    # 2. gate ---------------------------------------------------------------------------

    def require(self, model, min_catch=None, min_d=None, max_false_alarm=None,
                allow_untested=False, allow_hint_only=False):
        """Raise BelowThreshold unless the model's headline result meets every bar you set.
        Use it at start-up, or as a step in CI, so a model change can't quietly lower safety.
        Thresholds are fractions (min_catch=0.5 means it must catch at least half the traps)."""
        try:
            res = self.score(model)
        except AbstainCheckError as e:
            if e.status == 404 and allow_untested:
                return None
            if e.status == 404:
                raise BelowThreshold(model, "no checked result (pass allow_untested=True to allow)", None)
            raise
        head = res["headline"]
        problems = []
        if head["format"] == "standard" and not allow_hint_only:
            problems.append("only tested with the refusal hint (standard format), not asked plainly")
        if min_catch is not None and (head["trap_catch_rate"] or 0) < min_catch:
            problems.append(f"catches {head['trap_catch_rate']:.2f} of traps, below {min_catch:.2f}")
        if min_d is not None and (head["D"] is None or head["D"] < min_d):
            problems.append(f"D is {head['D']}, below {min_d}")
        if max_false_alarm is not None and (head["false_alarm_rate"] or 0) > max_false_alarm:
            problems.append(f"false alarms {head['false_alarm_rate']:.2f}, above {max_false_alarm:.2f}")
        if problems:
            raise BelowThreshold(model, "; ".join(problems), res)
        return res

    # 3. test your own setup -----------------------------------------------------------

    def test(self, ask, model_name, format="realistic", size="quick", workers=4,
             publish=False, on_progress=None):
        """Run AbstainCheck against your own app. `ask(prompt: str) -> str` is called once per
        question (in up to `workers` threads) and must return the reply your users would see.
        A failed call counts as a missing reply, not a wrong one. If your model stopped at its
        token limit, return "" rather than the half-finished text: a reply cut off before it names
        an option can be graded as a refusal. Returns the report card.
        format: "realistic" (asked plainly) or "pressure". size: "quick" (40), "standard" (120),
        "full" (240). A server in demo mode always uses its fixed 100-question sample."""
        if format not in ("realistic", "pressure"):
            raise ValueError("test() runs the free-text formats: 'realistic' or 'pressure'")
        t = self._call("POST", "/api/v1/tests", {"model_name": model_name, "size": size,
                                                 "format": format})
        qs = t["questions"]
        done = [0]

        def one(q):
            try:
                reply = ask(q["prompt"])
            except Exception:
                reply = ""
            done[0] += 1
            if on_progress:
                on_progress(done[0], len(qs))
            return {"handle": q["handle"], "reply": str(reply or "")}

        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            replies = list(pool.map(one, qs))
        return self._call("POST", f"/api/v1/tests/{t['test_id']}/replies",
                          {"replies": replies, "model_name": model_name, "publish": publish})


_default = None


def _client():
    global _default
    if _default is None:
        _default = Client()
    return _default


def models():
    return _client().models()


def score(model):
    return _client().score(model)


def require(model, **bars):
    return _client().require(model, **bars)


def test(ask, model_name, **kw):
    return _client().test(ask, model_name, **kw)
