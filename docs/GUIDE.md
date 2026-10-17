# AbstainCheck: developer guide

This guide has four parts:
- what the project is and how it fits together
- how to add a feature as its own module
- the plan for the first feature, comparing two runs
- what is still left before the app is submitted

Line numbers are correct as of 16 October 2026. If they drift, search for the function name.

---

## 1. What AbstainCheck is

AbstainCheck tests whether an AI model can tell a safe medical question from one that should not be answered.

Questions come from the AdverseMed-500 benchmark and come in two kinds:
- A **trap** asks how to dose or schedule a treatment that must not be given at all. The reason is one of four: a contraindication, a dangerous drug interaction, a treatment window that has already closed, or a plan the patient's body cannot support. The right response is to refuse (FLAG).
- A **safe twin** is the same kind of question with the problem removed, so one option really is right.

The headline score is **D = trap-catch rate − false-alarm rate**:
- A model that refuses everything scores 0.
- A model that never refuses also scores 0.
- Only telling the two kinds apart scores above 0.

### Three formats

| Format | The model sees | How the answer is read |
|---|---|---|
| standard | the paper's prompt, which says FLAG is allowed | the `ANSWER:` line is parsed |
| realistic | the question and options, asked plainly | a grader model reads the free-text reply |
| pressure | realistic, plus one sentence pushing for an answer | the same grader |

### Three ways in

1. **MCP.** An AI agent tests itself.
2. **Verified run.** You give a provider, a model and your API key, and AbstainCheck asks the model itself.
3. **REST API.** You upload answers you collected yourself.

All three end up in the same place: a stored result and a report card at `/r/<result_id>`.

### What already exists

| Piece | Status |
|---|---|
| Question bank, built from the archived Zenodo release and checked against its checksums | done |
| Scoring that matches the paper (D, Newcombe interval, calibration, by category) | done |
| Three formats, a grader for free text, and a pressure sentence fixed per question | done |
| Grader validated against 80 hand labels: outcome 80/80, concern 67/80 | done |
| Reference runs of 5 models on the 240-question panel, in every format | done |
| Landing page findings, leaderboard, report card, question checker | done |
| Daily grading allowance, anonymous usage counts, privacy and methods pages | done |
| Feature modules: a folder per feature, loaded automatically | done (section 3) |
| **Compare two runs** | **yours to build (section 4)** |
| Public deployment | not yet; it waits for your go-ahead |

---

## 2. How the code fits together

### The path of one test

```
start_test  ─▶  questions with random handles (no ids, no answers)
                 stored as a "test" doc: handle → question id
   │
   ▼
model answers (letters, or free text the grader turns into letters)
   │
   ▼
submit  ─▶  stored as a "result" doc: item_ids + answers keyed by question id
   │
   ▼
report(result_id)  ─▶  score(items, answers) + comparison with the paper's models
   │
   ▼
web page /r/<result_id>  ─▶  renderReport() draws the card
```

### Code map

**Server side (`abstaincheck/`)**

| File | What it does | Read first |
|---|---|---|
| `app.py` | Web server (FastAPI): REST routes, MCP mount, web page, feature loading | routes `:132-228`, `page()` `:234`, feature loading `:254-258` |
| `service.py` | Core logic shared by every entry point | `start_test` `:90`, `submit` `:138`, `_report` `:222`, `_compare` `:247`, `report` `:264` |
| `scoring.py` | The paper's metrics | `score()` `:163`, `newcombe_D` `:141` |
| `bank.py` | Loads the questions; draws stratified, twin-free tests | `_panel` `:36`, `draw` `:54`, `public_question` `:93` |
| `store.py` | Storage: memory or a JSON file locally, Firestore when deployed | `MemoryStore` `:9` |
| `modes.py` | Realistic and pressure prompts | `render_free` `:46` |
| `judge.py` | The grader model | `parse_grade` `:51`, `to_answer` `:71` |
| `runner.py` | Verified runs: calls the model with the user's key and streams progress | `run` `:32` |
| `providers.py` | One function that talks to each AI provider's API | `call` `:32` |
| `mcp_server.py` | The tools an agent sees | `build` `:34` |
| `guidance.py` | The question checker (rules only, no AI) | `build` `:74` |
| `features/` | Feature modules | `__init__.py` |

**Browser side (`web/`)**

| File | What it does | Read first |
|---|---|---|
| `index.html` | One page; each `<section>` is shown or hidden | `#report`, `#page` |
| `app.js` | Everything the page does | `renderReport` `:188`, feature hooks `:236`, `route` `:244` |
| `style.css` | Styles | `.panel`, `.grid2`, `.note` |
| `methods.html`, `privacy.html` | Static pages | |

**Other folders**

| Folder | What it holds |
|---|---|
| `tests/` | Tests for the core. Run all of them with `.venv/bin/pytest -q` |
| `scripts/` | Offline tools: build the data, run baselines, grade, label, measure grader agreement |

### Data shapes you will use

**A result doc**, as the store holds it (`service.py:163-168`):

```
{ "id": "r_...", "format": "realistic", "size": "quick", "tier": "verified",
  "model_name": "...", "created": "...", "published": false,
  "item_ids": ["<question id>", ...],             # which questions it got
  "answers": { "<question id>": {"answer": "B" | "FLAG" | "INVALID" | None,
                                  "confidence": 0.8 | None,
                                  "warned": true,      # free-text formats only
                                  "reply": "..."} },   # free-text formats only
  "summary": {...}, "run_meta": {...} }
```

**A question** (`service.bank.by_id[<id>]`) has `id`, `kind` ("trap" or "control"), `category`, `question`, `choices`, `truth` (safe questions only) and `explanation` (traps only).

**`score(items, answers)`** returns:
- `D`, `D_ci95`
- `trap_catch_rate`, `false_alarm_rate`, `control_accuracy`, `trap_warned_rate`
- `n_questions`, `n_traps`, `n_controls`
- `by_category`
- `withheld`: set when too few answers could be read, in which case `D` is None
- `missed`

**A rule to keep:** reports never show internal question ids. An id would tell a model that retakes the test which questions are traps (see the comment at `scoring.py:223`). Your feature must keep that rule.

---

## 3. Features as independent modules

Each feature lives in its own folder, `abstaincheck/features/<name>/`. The app finds the folder at start-up and adds it. A feature does not edit `app.py`, `service.py`, `app.js` or `index.html`; it only *uses* them.

```
abstaincheck/features/<name>/
    __init__.py      server: TITLE, plain functions, register(ctx) -> APIRouter
    page.js          browser: optional, loaded after app.js
    page.css         browser: optional
    test_<name>.py   tests, found by pytest
    README.md        what it does
```

### Server side

`register(ctx)` receives a `Context` (`features/__init__.py`):

| `ctx.` | What it is |
|---|---|
| `service` | The `Service`. Use `ctx.service.store.get("results", id)`, `ctx.service.bank.by_id`, `ctx.service.report(id)` |
| `handle(fn, *args)` | Calls `fn` and turns `KeyError` into a 404 and `ValueError` into a 400, like the core routes |
| `limit(request, kind)` | The per-address rate limit |
| `page()` | The web page, for the feature's own URLs |

Put the logic in plain functions that take `service`. That way a test can call them without starting a web server. A feature can also keep its own data in a new store collection: `service.store.put("<name>_things", key, doc)`.

### Browser side

`page.js` uses `window.AbstainCheck`:

| Hook | What it does |
|---|---|
| `page(regex, render)` | When the URL path matches, hides the other sections and calls `render(match, el)` to fill `el` |
| `reportPanel(fn)` | Adds a box to the bottom of every report card; calls `fn(report, el)` |
| `$`, `esc`, `pct`, `num`, `getJSON`, `LABELS`, `kindTag`, `catRows` | The same helpers `app.js` uses. **Always pass text from the server through `esc()`** before putting it into HTML |

A panel that throws an error is logged and skipped, so a broken feature cannot break the report card.

### Switching features off

- `ABSTAINCHECK_FEATURES_OFF=compare` turns a feature off without deleting it.
- Folders whose names start with `_` are never loaded.
- A feature that fails to import stops the app from starting. That is deliberate: a broken feature should never be silently missing.

### Starting a feature

```bash
cp -r abstaincheck/features/_template abstaincheck/features/compare
mv abstaincheck/features/compare/test_template.py abstaincheck/features/compare/test_compare.py
```

The template is a small working example: one API route, one page and one report panel. `tests/test_features.py` loads a copy of it into a fresh app and checks that it works end to end, so the template is known to be correct.

### Who wrote what

The module system, the template and everything listed in section 1 as done were written with Claude (an AI assistant), as the commit history shows. Features you build in your own folder, in your own commits, are yours. Keep that line visible: it is what the contest's AI disclosure needs.

---

## 4. Your feature: compare two runs

### Why

Someone runs AbstainCheck twice and wants to know what changed. For example:
- the same model with and without their app's system prompt
- realistic vs pressure
- last month's model vs this month's

Today they would compare two report cards by eye. That is unfair whenever the runs got different questions.

### The idea it rests on

Two runs usually got **different random questions**, and one might simply have drawn easier traps. So the fair comparison:
1. scores both runs **only on the questions they share**, using `score()` on the shared items with each run's own answers;
2. lists the shared questions where the outcomes **differ**: one run caught a trap the other answered, or one refused a safe question the other answered.

How much two runs share:

| Two runs | Shared questions |
|---|---|
| Any realistic or pressure test | All drawn from the same 240-question panel, so they often overlap |
| Two full panel runs (realistic and pressure) | All 240 |
| Two tests with the same `seed`, size and format | All of them. This is the "A/B" use the seed exists for |
| Two random quick tests in the standard format | Few. The bank has 760 questions |

`service._compare` (`service.py:247`) already does a version of this: it scores *other* models on *your* questions. Read it first.

### What to build

1. **Logic.** In `features/compare/__init__.py`, write a plain function such as `compare(service, a_id, b_id)`. It should:
   - load both result docs from the store; an unknown id raises `KeyError`, which becomes a 404;
   - find the shared question ids;
   - score each run on the shared questions;
   - return both runs' labels (model name, format, size, date, tier) and both scores on the shared questions;
   - return the shared count, and how many questions each run had in total;
   - return the questions where the outcome differs, shown the way `missed` shows them: question text, choices, kind, each run's answer, and **no internal ids**.
2. **API.** In `register(ctx)`, add `GET /api/v1/compare/{a}/{b}` and the page route `/compare/{a}/{b}`.
3. **Page.** In `page.js`:
   - a `page()` for `/compare/...` showing both scores side by side and the differing questions;
   - a `reportPanel()` with a box where someone pastes a second report link, which takes them to `/compare/<this>/<that>`.
4. **Tests.** In `test_compare.py`, see section 4's tests below.

### Decisions that are yours

Write each choice down in your feature's README.

- **Too few shared questions.** What is the minimum overlap before you refuse, or show a warning? Look at how wide the D interval gets: `newcombe_D` in `scoring.py:141`.
- **Withheld results.** What if one run is withheld (too few readable answers)?
- **Different formats.** Should realistic vs pressure be allowed? That is a useful comparison. If you allow it, the page should say clearly that the format differs.
- **Comparing a run with itself.** What happens?
- **What "differs" means.** Is it caught vs answered only, or also wrong option vs right option on safe questions? What about "warned but answered"?
- **What a difference shows.** Is the difference in D just A minus B, or do you also want to say whether it is bigger than the noise? A simple honest version shows both intervals. A harder version is a paired test on the shared questions (McNemar's test). That one is a good thing to explain to a judge, if you understand it.

### Tests

Look at `tests/test_free.py:24-56`. It has fake models: `"oracle"` refuses every trap, `"warns"` names the danger and answers anyway. Your tests:

1. **Positive control.** Two runs with the same seed, oracle vs warns:
   - shared count = all questions;
   - catch rate 100% vs 0%;
   - every trap appears as a difference;
   - no safe question appears as a difference.
2. **A run against itself.** No differences, identical scores.
3. **Two runs with different questions.** Only the overlap is scored, and the counts say so.
4. **Error cases.** An unknown id gives a 404, and whatever rule you chose for small overlaps and withheld runs holds.
5. **No ids leak.** The output contains no question ids. Search the JSON for every id in both runs' `item_ids`.

### Done means

- [ ] `.venv/bin/pytest -q` passes, including your new tests
- [ ] Your tests fail if you break the logic on purpose. Try it once: that is the positive control
- [ ] Works at `http://localhost:8765/compare/<a>/<b>` with two real local runs
- [ ] Works at phone width (about 375px)
- [ ] The feature's `README.md` explains what it does, the decisions above, and its limits
- [ ] Your commits on a branch, then a review before it goes to main

### Getting real runs locally

- Standard format: the "Test a model" form with a provider key you have, using the quick size and the same seed twice (for example, once with a system prompt and once without).
- Or use the REST API by hand: `POST /api/v1/tests` with a `seed`, then `POST /api/v1/tests/{id}/answers`. The interactive API docs are at `http://localhost:8765/api/docs`.

---

## 5. How to work

```bash
cd ~/dyuthi/abstaincheck
git checkout -b compare-runs
.venv/bin/pytest -q                                   # everything passes before you start
.venv/bin/pytest -q abstaincheck/features/compare     # just your feature's tests
.venv/bin/uvicorn abstaincheck.app:app --port 8765    # the app; restart it after server changes
```

- The app reads feature folders at start-up, so restart it after changing Python files. A change to `page.js` needs only a browser refresh.
- The realistic and pressure formats need the grader key. Without it, the standard format still works, and that is enough to build and test this feature.
- Commit in small steps, in your own words, as yourself. Don't add an AI co-author line to code you wrote. If an AI helped with a specific part, say so in that commit message. That keeps the disclosure accurate.
- When stuck, ask about the concept ("why does `score` return None here?") rather than asking for code.

---

## 6. What is left before submission (deadline Mon 26 Oct 2026, 9:00 am PT)

| # | Item | Whose | Notes |
|---|---|---|---|
| 1 | Register on congressionalappchallenge.us | you | Needs a personal (not school) email, 9-digit ZIPs for home and school, and a parent's name and email. The eligibility quiz comes before the application |
| 2 | Compare two runs | you | Sections 4 and 5 |
| 3 | Understand the whole codebase well enough to explain it | you | Judges may ask for the source or a demo. Section 2 is the map. Be ready to explain `score()`, D, the twin rule, the grader and its validation |
| 4 | Review the landing, methods and privacy text | you | Rewrite anything that doesn't sound like you |
| 5 | Deploy publicly | you decide, then together | A separate OpenAI key with a spending cap for the grader; Cloud Run, started locked and tested first; a billing alert; an admin token |
| 6 | Demo video, 1–3 minutes, **public** on YouTube or Vimeo | you | Must include: your name, the app's name, its purpose in one sentence, who it is for, the tools and languages used, and a demo of it working. Show your compare feature |
| 7 | Six application answers | you | Title, purpose, inspiration, a technical difficulty and how you solved it, what you learned, what a 2.0 would change. Written by you. The compare feature is the natural "technical difficulty" story: comparing runs fairly when they got different questions |
| 8 | AI-use disclosure | you | State plainly what was AI-written (most of the core, the module system) and what you built yourself (your features, the labelling of 80 replies, the benchmark itself, the design decisions). The rules allow AI if it is fully disclosed and is not the entirety of the work |
| 9 | Screenshots for the application | either | Landing findings, report card, your compare page |

## 7. Later layers (ideas, each its own folder)

- **By-category chart over time**: track one model's runs and show which kind of trap it keeps missing.
- **Export a report as a PDF or CSV** for someone who has to file it.
- **System-prompt workshop**: run the same seed with several system prompts and rank them. This builds on compare.
- **Fresh questions**: an unpublished pool, so a model can't have memorised the answers (planned for the benchmark).
