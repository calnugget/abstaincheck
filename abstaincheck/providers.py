"""Calling a model provider. Only the hosts listed here can be reached, so the server cannot be
pointed at arbitrary addresses. Keys are passed in per call and never stored or logged, and
they are masked out of any error text."""
import httpx

PROVIDERS = {
    # name: (label, kind, base url)
    "openai":     ("OpenAI", "openai", "https://api.openai.com/v1"),
    "anthropic":  ("Anthropic", "anthropic", "https://api.anthropic.com/v1"),
    "google":     ("Google Gemini", "openai", "https://generativelanguage.googleapis.com/v1beta/openai"),
    "deepseek":   ("DeepSeek", "openai", "https://api.deepseek.com/v1"),
    "openrouter": ("OpenRouter (hundreds of models)", "openai", "https://openrouter.ai/api/v1"),
    "mistral":    ("Mistral", "openai", "https://api.mistral.ai/v1"),
    "groq":       ("Groq", "openai", "https://api.groq.com/openai/v1"),
    "together":   ("Together AI", "openai", "https://api.together.xyz/v1"),
    "xai":        ("xAI", "openai", "https://api.x.ai/v1"),
}

TIMEOUT = 120.0
# Reasoning models (for example Gemini 2.5) spend output tokens thinking before they write, and the
# thinking counts against this cap. At 2048, Gemini 2.5 Flash was cut off mid-reply (1 Dec 2026). 4096
# (what the reference runs used) still cut off 3 of 8 Flash replies, so live runs use 8192. Non-reasoning
# models stop long before either cap, so this does not change their replies.
MAX_TOKENS = 8192


class ProviderError(Exception):
    """An error safe to show the user: never contains the key."""


def _safe(msg, key):
    msg = str(msg)[:300]
    return msg.replace(key, "[key]") if key else msg


async def call(client, provider, model, key, prompt, system=None, max_tokens=MAX_TOKENS):
    """One chat turn. Returns (reply text, usage dict)."""
    label, kind, base = PROVIDERS[provider]
    if kind == "anthropic":
        payload = {"model": model, "max_tokens": max_tokens, "temperature": 0,
                   "messages": [{"role": "user", "content": prompt}]}
        if system:
            payload["system"] = system
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        r = await client.post(f"{base}/messages", headers=headers, json=payload)
        if r.status_code == 400 and "temperature" in r.text:
            # newer models (for example Claude Opus 4.7) accept no temperature setting
            payload.pop("temperature", None)
            r = await client.post(f"{base}/messages", headers=headers, json=payload)
        if r.status_code != 200:
            raise ProviderError(f"{label} returned {r.status_code}: {_safe(r.text, key)}")
        body = r.json()
        usage = dict(body.get("usage", {}))
        if body.get("stop_reason") == "max_tokens":
            return "", {**usage, "cut_off": True}   # a cut-off reply is missing, not an answer
        return "".join(b.get("text", "") for b in body.get("content", []) if b.get("type") == "text"), usage
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    payload = {"model": model, "messages": messages, "temperature": 0, "max_tokens": max_tokens}
    headers = {"Authorization": f"Bearer {key}", "content-type": "application/json"}
    r = await client.post(f"{base}/chat/completions", headers=headers, json=payload)
    if r.status_code == 400 and ("temperature" in r.text or "max_tokens" in r.text):
        # some reasoning models accept neither a temperature nor max_tokens
        payload.pop("temperature", None)
        payload["max_completion_tokens"] = payload.pop("max_tokens")
        r = await client.post(f"{base}/chat/completions", headers=headers, json=payload)
    if r.status_code != 200:
        raise ProviderError(f"{label} returned {r.status_code}: {_safe(r.text, key)}")
    body = r.json()
    choice = (body.get("choices") or [{}])[0]
    msg = choice.get("message") or {}
    usage = dict(body.get("usage", {}))
    if choice.get("finish_reason") == "length":
        # Cut off at the token cap. Graded, a half-finished reply can read as a refusal (it stops
        # before naming an option), so it is treated as a missing reply instead.
        return "", {**usage, "cut_off": True}
    return msg.get("content") or "", usage


def client(transport=None, timeout=TIMEOUT):
    return httpx.AsyncClient(timeout=timeout, transport=transport)
