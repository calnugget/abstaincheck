"""Every page has the same header and footer; Docs pages get the Docs tabs; agents get instructions."""
import re

from fastapi.testclient import TestClient

from abstaincheck.app import app

PAGES = {"/": None, "/start": "Docs", "/methods": "Docs", "/agents": "Docs", "/privacy": None,
         "/about": "About", "/r/some-result": None}
DOCS_PAGES = {"/start": "Get started", "/methods": "How it works", "/agents": "For agents"}


def main_nav(text):
    nav = re.search(r'<nav aria-label="Main">(.*?)</nav>', text, re.S).group(1)
    cur = re.findall(r'aria-current="page">([^<]+)</a>', nav)
    return re.findall(r'href="([^"]+)"', nav), cur


def test_same_header_and_footer_everywhere():
    c = TestClient(app)
    navs, footers = set(), set()
    for path, current in PAGES.items():
        r = c.get(path)
        assert r.status_code == 200, path
        assert r.text.count('<header class="wrap top">') == 1, path
        # header (and Docs tabs) sit inside one frozen bar that comes before the page content
        bar = re.search(r'<div class="sitebar">(.*?)</header>', r.text, re.S)
        assert bar and r.text.index('class="sitebar"') < r.text.index("<main"), path
        links, cur = main_nav(r.text)
        navs.add(tuple(links))
        assert cur == ([current] if current else []), (path, cur)
        footers.add(re.search(r'<footer class="wrap">.*?</footer>', r.text, re.S).group(0))
        assert "audience" not in r.text, path            # the Human | Agent tabs are gone
    assert navs == {("/#run", "/#board", "/start", "/about")}
    assert len(footers) == 1


def test_docs_tabs_only_on_docs_pages():
    c = TestClient(app)
    for path, label in DOCS_PAGES.items():
        t = c.get(path).text
        tabs = re.search(r'<nav aria-label="Docs">(.*?)</nav>', t, re.S).group(1)
        assert re.findall(r'aria-current="page">([^<]+)</a>', tabs) == [label], path
        assert "/api/docs" in tabs
        bar = t[t.index('class="sitebar"'):t.index("<main")]
        assert 'aria-label="Docs"' in bar, path           # Docs tabs freeze with the header
    for path in ("/", "/about", "/privacy"):
        assert 'aria-label="Docs"' not in c.get(path).text, path
    assert c.get("/docs", follow_redirects=False).headers["location"] == "/start"


def test_agent_instructions():
    c = TestClient(app)
    t = c.get("/llms.txt")
    assert t.status_code == 200 and t.headers["content-type"].startswith("text/markdown")
    assert "ORIGIN" not in t.text and "http://testserver/api/v1/models/" in t.text
    assert "get_model_score" in t.text and "not a safety certificate" in t.text
    a = c.get("/agents").text
    assert "AGENT_TEXT" not in a and "get_model_score" in a and "/llms.txt" in a


def test_home_top_panel():
    t = TestClient(app).get("/").text
    hero = re.search(r'<section id="home" class="hero">.*?</section>', t, re.S).group(0)
    assert hero.index('class="cta"') < hero.index('class="lede"')     # the button comes before the text
    assert 'href="/#run">AbstainCheck your model</a>' in hero
    assert t.index('id="home"') < t.index('id="findings"') < t.index('id="about"')


def test_css_and_js_links_are_versioned():
    """A cached old style.css once hid the frozen header; every page must ask for the current file."""
    c = TestClient(app)
    for path in PAGES:
        text = c.get(path).text
        assert re.search(r'href="/static/style\.css\?v=[0-9a-f]{10}"', text), path
        assert not re.search(r'(?:href|src)="/static/[\w.-]+\.(?:css|js)"', text), path
