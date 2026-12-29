# fitness-dashboard

[![CI](https://github.com/calebhadley1/fitness-dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/calebhadley1/fitness-dashboard/actions/workflows/ci.yml)

**An AI-assisted training planner on my own Garmin data. The language model suggests, tested code calculates, and I decide.**

Services like Garmin Coach build a plan around one main goal. I have three for 2027: a half marathon, a HYROX and an Olympic triathlon. They compete for the same hours and the same recovery. This project syncs my watch data, compares it with one plan for the whole season, and prepares the facts for a weekly review, where Claude suggests changes to the plan. The review is built, but has not been through a real week yet.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/season-dark.png">
  <img src="docs/season-light.png" width="760" alt="Planned and completed training hours for every week of a season, with three races marked">
</picture>

*The season on the Goals page. All screenshots and examples here use made-up data.*

**What to look at, if you have a few minutes:**

- **LLM system design:** a [typed set of facts](src/fitness_dashboard/analysis/facts.py) goes in, and [a review with fixed limits](.claude/skills/weekly-review/SKILL.md) comes out
- **Data without look-ahead:** [a review of a past week](src/fitness_dashboard/analysis/review.py) counts only training and health data dated up to its end
- **A sync that survives bad data and interruptions:** [the code](src/fitness_dashboard/ingestion/sync.py), and [the random-input tests](tests/test_properties.py) that try to break it

**Stack:** Python · pandas · Pydantic · pandera · SQLite · Streamlit · Altair · Claude Code · pytest · Hypothesis · Pyright · Ruff · GitHub Actions

## How it works

```mermaid
flowchart TB
    garmin["Garmin API"] -->|"sync and validate"| db[("SQLite")]
    db --> calc["Calculations in tested code"]
    plan["Season plan"] --> calc
    calc --> dash["Dashboard"]
    calc -->|"facts as JSON"| llm["Weekly review with Claude,<br/>based on research notes"]
    llm -->|"changes I approve"| plan
```

Claude also drafted the first season plan, from the research notes, my goals and my recent training. The dashboard itself makes no AI calls.

| Page | What it answers |
|---|---|
| **This week** | What do I do today? What is done, missed or still to do? |
| **Goals** | Am I keeping up with the season? How close is my recent training to each race's distances? |
| **Metrics** | How are my sports balanced, and how are load and recovery developing? |

<details>
<summary>See the This week page</summary>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/this-week-dark.png">
  <img src="docs/this-week-light.png" width="640" alt="One week: hours done per sport against the plan, and the result of each session">
</picture>

</details>

## The language model's part

A model that adds up training hours itself can get them wrong and still sound sure. So the weekly review starts from calculated facts instead of raw records: `fitness-dashboard review` works out the week and prints it as JSON. This is part of one:

```json
{
  "planned_h": 7.75,
  "done_of_plan_h": 6.7,
  "next_long_run": { "day": "2027-03-09", "planned_km": 11.0, "limit_km": 10.8 },
  "recovery": { "hrv_ms_7_days": 63.4, "hrv_ms_28_days": 61.4, "hrv_nights": 7 },
  "sync": { "covers_the_week": true, "problems": [] }
}
```

Here the next long run is planned above the limit, so the review is told to point that out and suggest 10.8 km. The limit is 10% more than the longest run of the last 30 days. In [a study of 5,205 runners](knowledge/combining.md#build-up-single-runs-slowly), injuries were more common after longer jumps. The study is observational, so it shows a link and not a cause.

| Risk | How the review is designed |
|---|---|
| Wrong arithmetic | Code calculates the facts, and the model is told to use them as printed |
| Unsupported advice | Each suggestion has to name a rule or a [research note](knowledge/README.md) with its evidence label, or say that it is the model's own judgment |
| Changing too much | At most three suggestions, only for weeks that have not started. "Change nothing" is the usual answer |
| Acting alone | It may edit only the values I approve, and then has to check that the plan still loads |
| Treating missing data as bad data | Gaps are null, and the facts say whether the sync covers the whole week |
| Instructions hidden in the data | Activity names are left out, and the model is told to treat the rest as data |

Code and tests stand behind the facts. The limits on the model are only instructions. The review runs in Claude Code, which can open other files in this folder, so leaving out activity names lowers the risk but is not a security barrier.

## Data problems worth solving

- **Look-ahead.** Recovery averages for a past week also counted the days after it. Checked on a year of real data, the averages were wrong for all 52 weeks. This was fixed before the weekly review was added, and [a test now covers it](https://github.com/calebhadley1/fitness-dashboard/pull/14). Records are selected by their own date, so late uploads and corrections still count.
- **Missing is not zero.** A night without the watch is a gap, not a bad night's sleep. A recovery average needs values for at least half of its days. Training totals are simpler: an activity without a duration or load adds nothing. A session since the last sync is "Not synced yet", not "Missed".
- **Records that change shape.** Garmin's client returns untyped JSON, so [the main values are declared with their types](src/fitness_dashboard/store/records.py). If one of them can't be read, the rest is kept, and the page says so. The next sync fetches the record again. The raw record is kept, so a new column needs no new download.
- **Interrupted syncs.** Days are saved in an order that never leaves a hole, so the next sync can resume from the last one. An activity is deleted only after Garmin confirms that it is gone.
- **Matching plans with reality.** A session moved to another day of the same week still counts. Each training is [matched with the session it fits best](src/fitness_dashboard/analysis/matching.py) by day and length, and is never counted twice.

## Testing

More than 270 test cases run offline, on two Python versions, with a fake Garmin client and the real database code. [Tests with random input](tests/test_properties.py) check rules that must always hold: an interrupted sync ends with the same data as an uninterrupted one, and every training is counted exactly once. [They found two bugs](https://github.com/calebhadley1/fitness-dashboard/pull/28) that the examples had missed, such as a negative duration that lowered the training hours.

CI also checks types, table columns and which folder may import which. I build this with AI coding agents, and those checks help keep their changes within the design. [AGENTS.md](AGENTS.md) and [REVIEW.md](REVIEW.md) are the rules they follow.

## Design decisions

| Decision | Why | What it costs |
|---|---|---|
| Rules instead of a trained model | One person's data is little to learn from, and I can compare a rule with its source | Limits come from groups of athletes, not from how I respond |
| The model stays outside the app | The dashboard works without it, and every number can be tested | The review is started by hand |
| SQLite on one machine | One user and one sync a day don't need a database server | Cloud hosting will need a lasting disk or another database |
| Garmin's official API | It needs no unofficial login | It can't receive planned workouts, so they are exported as files |
| Health data and plans stay out of git | The code is public, my data isn't | You can't see my real results here |

## Limits

- The weekly review has not been used on a real week yet, and there is no evaluation set for its suggestions.
- The dashboard describes training. It does not predict race times or injuries.
- Garmin's own estimates, such as training load, are used as they come.

## Project layout

```text
knowledge/          research notes behind the plan
src/fitness_dashboard/
  garmin/           adapter for Garmin's API
  ingestion/        what to fetch, and what to do with the answer
  store/            the database, Garmin's records and the tables loaded from it
  planning/         the season plan, its sessions and the races
  analysis/         every calculation, and how training compares with the plan
  export/           workout files for the watch
  dashboard/        pages, sections and charts
```

## Run it yourself

You need [uv](https://docs.astral.sh/uv/), a Garmin account with data, and a [Garmin Personal API key](https://connect.garmin.com/app/settings/personalApiToken).

```bash
uv sync
mkdir -p private
cp .env.example .env
cp races.example.toml private/races.toml
cp plan.example.toml private/plan.toml
```

Then fill in the three files. Git ignores `.env`, `private/` and `data/`, where the database goes.

| File | What to set |
|---|---|
| `.env` | `GARMIN_PERSONAL_API_KEY` |
| `private/races.toml` | Your races |
| `private/plan.toml` | Your weekly hours and sessions |

```bash
uv run fitness-dashboard sync
uv run fitness-dashboard show
uv run fitness-dashboard review  # the facts about last week, as JSON
uv run fitness-dashboard export  # this week's workouts, as files for the watch
```

To review a week with [Claude Code](https://claude.com/claude-code), open it in this folder and type `/weekly-review`. It sends the facts about your training and health, and your plan, to Anthropic.

The export, also a button on the This week page, writes a file for each session that has a `workout` in `private/plan.toml`. Garmin's API and website don't accept planned workouts, so copy the files to `GARMIN/NewFiles` on the watch over USB. This has not been tried on a watch yet.

Good to know:

- **Sync now** on the dashboard does the same as `fitness-dashboard sync`.
- The first sync gets every activity and a year of daily health data. Add `--since 2022-01-01` to go further back.
- The dashboard is visible only to your own computer.
- Garmin's keys expire after at most a year, and its rate limits are not published.
- This is a personal project, not medical advice.

## What's next

- Times for the HYROX stations, which the synced data doesn't have
- Trying the exported workouts on a watch
- A daily sync in the cloud
