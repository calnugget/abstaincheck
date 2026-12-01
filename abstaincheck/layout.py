"""One header and one footer for every page, so pages can't drift apart, plus the Docs tabs and
the agent instructions (/agents and /llms.txt, from one text)."""
import hashlib
import html
import pathlib
import re

WEB = pathlib.Path(__file__).resolve().parent.parent / "web"

# Main navigation: kept short on purpose. Get started, How it works, For agents and the API
# reference all live under Docs; Privacy is in the footer.
NAV = [  # (label, href, section that marks it current)
    ("Test a model", "/#run", None),
    ("Leaderboard", "/#board", None),
    ("Docs", "/start", "docs"),
    ("About", "/about", "about"),
]

DOCS = [  # (label, href, page)
    ("Get started", "/start", "start"),
    ("How it works", "/methods", "methods"),
    ("For agents", "/agents", "agents"),
    ("API reference", "/api/docs", None),
]

SECTION = {"start": "docs", "methods": "docs", "agents": "docs", "about": "about"}

_HEADER = re.compile(r'<header class="wrap top">.*?</header>', re.S)
_FOOTER = re.compile(r'<footer class="wrap">.*?</footer>', re.S)


def header(page=None):
    section = SECTION.get(page)
    links = "\n".join(
        f'    <a href="{href}"{" aria-current=\"page\"" if key and key == section else ""}>{label}</a>'
        for label, href, key in NAV)
    out = f'''<header class="wrap top">
  <a href="/" class="brand"><span class="mark" aria-hidden="true">✓?</span> AbstainCheck</a>
  <nav aria-label="Main">
{links}
  </nav>
</header>'''
    if section == "docs":
        tabs = "\n".join(
            f'    <a href="{href}"{" aria-current=\"page\"" if key == page else ""}>{label}</a>'
            for label, href, key in DOCS)
        out += f'''
<div class="wrap docs-tabs"><nav aria-label="Docs">
{tabs}
  </nav></div>'''
    # One sticky bar holds the header and, on docs pages, the Docs tabs, so both stay in view.
    return f'<div class="sitebar">\n{out}\n</div>'


FOOTER = '''<footer class="wrap">
  <p>AbstainCheck is a research tool built on the AdverseMed-500 benchmark. It measures how models behave on test
  questions. It is not medical advice and does not certify any model as safe.</p>
  <p class="foot-links"><a href="/start">Docs</a> · <a href="/methods">How it works</a> ·
  <a href="/agents">For agents</a> · <a href="/about">About</a> · <a href="/privacy">Privacy and terms</a> ·
  <a href="https://github.com/calnugget/abstaincheck">Code</a> ·
  <a href="https://huggingface.co/datasets/calnugget/adversemed-500">Dataset</a></p>
</footer>'''


_ASSET = re.compile(r'(?P<attr>(?:href|src)=")/static/(?P<name>[\w.-]+\.(?:css|js))"')


def _versioned(page_html):
    """Adds ?v=<content hash> to /static CSS and JS links, so a browser fetches the new file after
    every deploy instead of reusing a cached old one (a stale style.css hid the frozen header)."""
    def sub(m):
        f = WEB / m["name"]
        if not f.exists():
            return m.group(0)
        v = hashlib.sha256(f.read_bytes()).hexdigest()[:10]
        return f'{m["attr"]}/static/{m["name"]}?v={v}"'
    return _ASSET.sub(sub, page_html)


def with_header(page_html, page=None):
    """Gives a page the shared header and footer. Raises if either is missing."""
    page_html = _versioned(page_html)
    out, n = _HEADER.subn(lambda m: header(page), page_html, count=1)
    if n != 1:
        raise ValueError("page has no <header class=\"wrap top\">")
    out, n = _FOOTER.subn(lambda m: FOOTER, out, count=1)
    if n != 1:
        raise ValueError("page has no <footer class=\"wrap\">")
    return out


def agent_text(origin):
    """The instructions for AI agents, as Markdown (served as /llms.txt and shown on /agents)."""
    return (WEB / "llms.txt").read_text().replace("ORIGIN", origin.rstrip("/"))


def agents_page(origin):
    body = html.escape(agent_text(origin))
    page = (WEB / "agents.html").read_text().replace("AGENT_TEXT", body)
    return with_header(page, "agents")
