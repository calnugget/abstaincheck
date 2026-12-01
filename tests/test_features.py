"""The feature loader: a copy of the template, loaded into a fresh app, must work end to end."""
import re
import shutil
import sys

from fastapi import FastAPI
from fastapi.testclient import TestClient

from abstaincheck import features
from abstaincheck.app import handle, limit
from abstaincheck.service import Service
from abstaincheck.store import MemoryStore

TEMPLATE = features.__path__[0] + "/_template"


def fake_package(tmp_path, monkeypatch, names):
    pkg = tmp_path / "fakefeatures"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    for n in names:
        shutil.copytree(TEMPLATE, pkg / n)
    monkeypatch.syspath_prepend(str(tmp_path))
    for m in [m for m in sys.modules if m.startswith("fakefeatures")]:
        del sys.modules[m]
    return "fakefeatures"


def test_a_copied_template_is_loaded_and_works(tmp_path, monkeypatch):
    pkg = fake_package(tmp_path, monkeypatch, ["hello", "_skipped"])
    app, svc = FastAPI(), Service(MemoryStore())
    ctx = features.Context(service=svc, handle=handle, limit=limit, page=lambda: "PAGE")
    loaded = features.load(app, ctx, package=pkg)
    assert [f.name for f in loaded] == ["hello"]   # names starting with "_" are skipped
    css, js = features.page_tags(loaded)
    assert js == '<script src="/features/hello/page.js"></script>\n' and css == ""

    t = svc.start_test("quick", "m")
    rid = svc.submit(t["test_id"], [{"handle": q["handle"], "answer": "FLAG", "confidence": 1}
                                    for q in t["questions"]])["result_id"]
    c = TestClient(app)
    assert c.get(f"/api/v1/example/{rid}").json()["n_questions"] == 40
    assert c.get("/api/v1/example/nope").status_code == 404
    assert c.get(f"/example/{rid}").json() == "PAGE"
    assert "AbstainCheck" in c.get("/features/hello/page.js").text
    assert c.get("/features/hello/test_template.py").status_code == 404   # only page files are served


def test_a_feature_can_be_switched_off(tmp_path, monkeypatch):
    pkg = fake_package(tmp_path, monkeypatch, ["one", "two"])
    monkeypatch.setenv("ABSTAINCHECK_FEATURES_OFF", "one")
    assert [n for n, _ in features.discover(pkg)] == ["two"]


def test_the_page_has_the_feature_hooks():
    from abstaincheck import app as appmod
    c = TestClient(appmod.app)   # no lifespan: the MCP session manager may only start once per process
    html = c.get("/").text
    assert '<section id="page" hidden>' in html and re.search(r'<script src="/static/app\.js\?v=\w+"></script>', html)
    for f in appmod.loaded_features:
        if "page.js" in f.assets:
            assert f'/features/{f.name}/page.js' in html
    assert "window.AbstainCheck" in c.get("/static/app.js").text
