# fitness-dashboard

A personal training dashboard: sync Garmin data daily into SQLite, and show whether training fits the owner's 2027 goals (half marathon, HYROX, Olympic triathlon).

## Intended use

Judge designs against this. Anything built for more than this needs a reason.

- One user, looking at their own data
- Syncs about once a day, unattended
- SQLite on one machine: thousands of activities, a few years of daily records
- Runs on the owner's Mac. Cloud hosting is planned, so don't build for it yet, but point out anything that would block it.

## Commands

- Install: `uv sync`
- Check: `uv run ruff check . && uv run ruff format --check . && uv run pyright && uv run pytest`
- Run: `uv run fitness-dashboard sync`, then `uv run fitness-dashboard show`

## Rules

- This repository is public. Health data, race plans, locations and secrets stay out of git, including tests, screenshots, commit messages and PR text. They belong in `.env`, `private/` or `data/`.
- Tests run offline with made-up data. Fake the Garmin client instead of calling it.
- The page has no login, so it listens on localhost only. Don't change that without adding one.
- Use Garmin's official Personal API, never an unofficial login.

## Design

- Each outside dependency has one owner, and ruff enforces it: Garmin and HTTP in `garmin.py`, SQL in `storage.py`, Streamlit and Altair in `dashboard.py`. If the rule blocks you, move the code. Don't add an exemption.
- `cli.py` only handles arguments, messages and exit status. Wiring belongs in `app.py`.
- `metrics.py` holds every calculation, as plain functions that take data and today's date. `dashboard.py` only displays results.
- Every record from Garmin goes through a pydantic model in `records.py` before anything else uses it. What it cannot read is counted, shown on the page and fetched again by the next sync.
- Classes get their collaborators through the constructor.
- Store Garmin's raw record beside the columns taken from it, so a new column can be filled without fetching again.
- Before writing custom parsing, validation or retry code, look for a library that does it, and say in the PR what you found.
- Propose a short design and wait for the owner's approval before adding a data source, a page, a dependency or a storage change.

## Training data

- Missing is not zero. A day the watch wasn't worn is a gap in a line and is left out of averages.
- Say where a number comes from. Never present our own calculation as Garmin's, or an estimate as a fact.
- Show what happened before judging it. Low load can be a planned off-season. Don't make medical or injury claims.
- Days and weeks use the activity's local time. Weeks start on Monday.
- Before relying on a Garmin field, check that real records have it, then describe only its name and type in code and PRs.

## Finishing a change

1. A behavior change has a test that fails without it.
2. All the checks pass. Never weaken a check, skip a test or add an ignore to get there without saying so.
3. For a change to the page, open it and look at it in light and dark mode, with real data and with an empty database.
4. The README still matches.
5. The PR says what you verified and what you did not.

Keep a PR to one purpose. When the owner corrects you on something that will come up again, propose a rule here, or a lint rule if a tool can check it.

## Handling review findings

| Finding | Action |
|---|---|
| Bug that a failing test reproduces | Fix it and keep the test |
| Lint, typo, dead code | Fix it |
| Architecture, public behavior, database schema, security trade-off | Comment and let the owner decide |
| Style preference | Drop it, or propose a lint rule |

- Do at most two review rounds. The second checks only the fixes.
- Put fixes in their own commit.
- Never merge. The owner merges.
