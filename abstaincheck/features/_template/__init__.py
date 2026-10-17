"""Template for a new feature. Folders starting with "_" are not loaded, so this one never runs.

To start a feature:   cp -r abstaincheck/features/_template abstaincheck/features/<name>

This example adds an API route, a page at /example/{result_id}, and a line at the bottom of every
report card. Replace all three with your own feature.
"""
from fastapi import APIRouter

TITLE = "Example feature"


def summary(service, result_id):
    """The feature's logic, as a plain function so a test can call it without a web server."""
    rep = service.report(result_id, include_missed=False)
    return {"result_id": result_id, "model_name": rep["model_name"],
            "n_questions": rep["n_questions"], "D": rep["D"]}


def register(ctx):
    router = APIRouter()

    @router.get("/api/v1/example/{result_id}", summary="Example feature: a short summary of a result")
    def api(result_id: str):
        return ctx.handle(summary, ctx.service, result_id)

    @router.get("/example/{result_id}", include_in_schema=False)
    def page(result_id: str):
        return ctx.page()

    return router
