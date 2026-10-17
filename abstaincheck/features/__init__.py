"""Features: each one lives in its own folder here and is added to the app at start-up.

A feature is a folder abstaincheck/features/<name>/ holding:

    __init__.py    server side. Optional TITLE, and register(ctx) returning a FastAPI
                   APIRouter (or None). Put the feature's logic in plain functions so it can be
                   tested without a web server.
    page.js        optional, browser side. Loaded on every page after web/app.js; it uses the
                   window.AbstainCheck hooks (page, reportPanel and the helpers).
    page.css       optional styles, loaded after web/style.css.
    test_<name>.py its tests. `pytest` finds them.
    README.md      what it does and how it works.

Folders starting with "_" are skipped (see _template, the starting point for a new feature).
ABSTAINCHECK_FEATURES_OFF=name1,name2 turns features off without deleting them.
A feature that fails to import stops the app from starting, so a broken one is never hidden.
"""
import importlib
import os
import pathlib
import pkgutil
from dataclasses import dataclass, field
from typing import Callable

from fastapi.responses import FileResponse

ASSETS = ("page.js", "page.css")


@dataclass
class Context:
    """What the app hands each feature's register(ctx)."""
    service: object      # the Service: .store, .bank, .report(result_id), ...
    handle: Callable     # handle(fn, *args): turns KeyError into 404 and ValueError into 400
    limit: Callable      # limit(request, "test" | "run" | "check"): the per-address rate limit
    page: Callable       # page(): the web page, for a feature's own URLs such as /compare/...


@dataclass
class Feature:
    name: str
    title: str
    assets: list = field(default_factory=list)


def discover(package=__name__):
    """Yields (name, module) for every feature folder that is switched on, in name order."""
    pkg = importlib.import_module(package)
    off = {s.strip() for s in os.environ.get("ABSTAINCHECK_FEATURES_OFF", "").split(",") if s.strip()}
    for m in sorted(pkgutil.iter_modules(pkg.__path__), key=lambda m: m.name):
        if m.ispkg and not m.name.startswith("_") and m.name not in off:
            yield m.name, importlib.import_module(f"{package}.{m.name}")


def _serve(path):
    return lambda: FileResponse(path, headers={"cache-control": "no-cache"})


def load(app, ctx, package=__name__):
    """Adds every feature's routes and browser files to the app; returns what was loaded."""
    loaded = []
    for name, mod in discover(package):
        router = mod.register(ctx) if hasattr(mod, "register") else None
        if router is not None:
            app.include_router(router)
        folder = pathlib.Path(mod.__file__).parent
        assets = [a for a in ASSETS if (folder / a).exists()]
        for a in assets:
            app.add_api_route(f"/features/{name}/{a}", _serve(folder / a), include_in_schema=False)
        loaded.append(Feature(name, getattr(mod, "TITLE", name), assets))
    return loaded


def page_tags(loaded):
    """The <link> and <script> tags that put the features' browser files on the page."""
    css = "".join(f'<link rel="stylesheet" href="/features/{f.name}/page.css">\n'
                  for f in loaded if "page.css" in f.assets)
    js = "".join(f'<script src="/features/{f.name}/page.js"></script>\n'
                 for f in loaded if "page.js" in f.assets)
    return css, js
