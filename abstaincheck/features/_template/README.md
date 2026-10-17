# Example feature (template)

Copy this folder to start a new feature. It is skipped by the loader because its name starts with `_`.

| File | Side | What it holds |
|---|---|---|
| `__init__.py` | server | `TITLE`, the logic as plain functions, and `register(ctx)` returning an `APIRouter` |
| `page.js` | browser | `AbstainCheck.page(...)` for the feature's own page, `AbstainCheck.reportPanel(...)` for the report card |
| `page.css` | browser | optional styles |
| `test_template.py` | tests | rename to `test_<name>.py` |

Replace this README with what your feature does, how it works, and anything a reader should know
about its limits.
