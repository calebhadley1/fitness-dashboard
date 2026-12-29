# fitness-dashboard

A personal training dashboard: sync Garmin data daily into SQLite, and show whether training fits the owner's 2027 goals (half marathon, HYROX, Olympic triathlon).

## Intended use

Judge designs against this. Anything built for more than this needs a reason.

- One user, looking at their own data
- Syncs about once a day, unattended
- SQLite on one machine: thousands of activities, a few years of daily records
- Runs on the owner's Mac for now, with the sync started by hand. Cloud hosting is planned, and the cloud service will schedule the sync, so add no scheduling here. Don't build for the cloud yet, but point out anything that would block it.

## Commands

- Install: `uv sync`
- Check: `uv run ruff check . && uv run ruff format --check . && uv run lint-imports && uv run pyright && uv run pytest`
- Run: `uv run fitness-dashboard sync`, then `uv run fitness-dashboard show`, `review` for the facts about a week, or `export` for workout files

## Rules

- This repository is public. Health data, race plans, locations and secrets stay out of git, including tests, screenshots, commit messages and PR text. They belong in `.env`, `private/` or `data/`.
- Tests run offline with made-up data, and `tests/conftest.py` keeps the owner's files out of reach. Don't work around it.
- The page has no login, so it listens on localhost only. Don't change that without adding one.
- Use Garmin's official Personal API, never an unofficial login.

## Design

- Each capability has its own folder, and work on one should need no knowledge of the others:

  | Folder | Job | May import |
  |---|---|---|
  | `garmin/` | Talk to Garmin | `store/` |
  | `ingestion/` | Bring the stored data up to date | `garmin/`, `store/` |
  | `store/` | Save and load: the database, Garmin's records, the tables loaded from it | |
  | `planning/` | What is planned: season, sessions, races | |
  | `analysis/` | Every calculation on stored data, and how it compares with the plan | `store/`, `planning/` |
  | `export/` | Write planned workouts as files for the watch | `planning/` |
  | `dashboard/` | Display the results | `analysis/`, `export/`, `planning/`, `store/`, `config.py` |

  All of them may import `failures.py`, `sports.py` and `units.py`. `lint-imports` enforces this with the contracts in `pyproject.toml`. If it blocks you, move the code. Don't add an exemption. A new file or folder at the top level needs a place there.
- Each job is a class with one reason to change, and gets its collaborators through the constructor. A job returns what it did as a value. It does not keep state from one run to the next.
- When several functions take the same data, make them methods of a class that gets it once. Its constructor does what must always happen, such as counting a race once, so no caller has to remember it.
- When a change would give a file a second job, split the file in that change.
- Vendor code belongs in its own adapter, which returns the types in `store/` and reports errors with the exceptions in `failures.py`. Nothing outside `garmin/` knows Garmin's endpoints, paging or odd answers.
- Garmin's client returns untyped JSON. `store/records.py` is the only description of it: each value we use is declared once, with its type and its place in Garmin's record. Don't add a second schema or a mapping layer.
- A type lives in the folder of the capability it describes. If only one module uses it, it stays in that module. Put logic about a model's own data in its methods.
- A table that passes between modules has its columns described once: a table loaded from the database in `store/frames.py`, a calculated one in `analysis/frames.py`. Annotate it as `Frame[Activities]`, check it with `Activities.validate` where it is made, and write a column as `Activities.duration_s`, so Pyright finds a wrong name. No signature takes or returns a plain `pd.DataFrame`, and a test checks that.
- Validate config and Garmin's answers with pydantic models. What cannot be read is counted, shown on the page and fetched again by the next sync.
- Each outside dependency has one owner, and ruff enforces it: Garmin and HTTP in `garmin/`, FIT files in `export/`, SQL in `store/storage.py`, pandera in the two `frames.py`, Streamlit and Altair in `dashboard/`. The same goes for setup: settings are fields of `config.Settings`, commands use Typer in `cli.py`, and logging is set up in `logs.py`. If the rule blocks you, move the code. Don't add an exemption.
- `store/storage.py` saves and loads. It does not decide what to fetch or what to tell the user.
- `cli.py` only handles arguments, messages and exit status. Wiring belongs in `app.py`.
- In `analysis/`, each class gets its data through the constructor and has one job: `TrainingHistory` covers all training, `WeekProgress` one week against its plan, `SeasonProgress` every week of the plan, `RacePreparation` recent training against what a race asks, `RecoveryHistory` daily health, and `WeekReview` the facts for a weekly review. Facts carry no judgment and no activity names. Judging them is the job of the `weekly-review` skill, and only the owner approves a change to the plan. `dashboard/` only displays results.
- In `dashboard/`, `main.py` is the frame around every page: navigation, title, sync button and sync status. The button starts the `sync` command as its own process, so the dashboard still never calls Garmin. A file in `views/` loads one page's data, through `data.py` or `config.py`, and puts sections in order. `sections/` has one file for each part of a page, `charts/` one for each chart, and `theme.py` the colors. A new part of a page is a new file.
- Store Garmin's raw record beside the columns taken from it, so a new column can be filled without fetching again.
- Before writing code for a common job, such as parsing, validation, retries, settings or command-line options, look for a library that does it, and say in the PR what you found.
- Use a library the way it comes. Keep its defaults and let its own errors through. Add an option or a wrapper only for a need you can name in the PR.
- Propose a short design and wait for the owner's approval before adding a data source, a page, a dependency or a storage change, or a class that other modules will use.

## Training data

- Missing is not zero. A day the watch wasn't worn is a gap in a line and is left out of averages.
- Say where a number comes from. Never present our own calculation as Garmin's, or an estimate as a fact.
- Training advice must rest on a note in `knowledge/`. Follow the rules in its README when you add or change one.
- Write times and distances with `units.py`: "1 hour 30 min" instead of "1.5 h", and miles beside kilometers, like "5 km (3.1 mi)". Charts share the axis labels in `charts/common.py`.
- Show what happened before judging it. Low load can be a planned off-season. Don't make medical or injury claims.
- Days and weeks use the activity's local time. Weeks start on Monday.
- Before relying on a Garmin field, check that real records have it, then describe only its name and type in code and PRs.

## Tests

Choose the kind of test by what can go wrong:

| What can go wrong | Test |
|---|---|
| A calculation | An example with the expected value worked out by hand, not copied from the output |
| A limit, such as 7 days or half the time | A case on each side of it |
| A rule that must hold for any input, such as "nothing is counted twice" | `tests/test_properties.py`, with Hypothesis |
| Garmin sends something odd | `tests/test_properties.py`, where a new value from Garmin joins the records at random |
| The parts don't fit together | `tests/test_end_to_end.py`, from the fake Garmin to the page |

- Fake only what is outside this project, such as Garmin or the date. Use the real database code.
- Make tables with `tests/tables.py`, the database with the `storage` fixture, and Garmin's answers with `tests/fake_garmin.py`.
- When Hypothesis finds a bug, fix it and add its example as a normal test. If it is an old bug, say so and fix it in its own commit.
- Coverage shows what no test runs, not what is tested. There is no target for it.

## Finishing a change

1. A behavior change has a test that fails without it.
2. All the checks pass. Never weaken a check, skip a test or add an ignore to get there without saying so.
3. For a change to the page, open it and look at it in light and dark mode, with real data and with an empty database.
4. The README still matches.
5. The PR says what you verified and what you did not.

Keep a PR to one purpose. When the owner corrects you on something that will come up again, propose a rule here, or a lint rule if a tool can check it. When a refactor replaces a pattern, the same PR adds the check that keeps the old one out.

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
