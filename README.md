# fitness-dashboard

[![CI](https://github.com/calebhadley1/fitness-dashboard/actions/workflows/ci.yml/badge.svg)](https://github.com/calebhadley1/fitness-dashboard/actions/workflows/ci.yml)

**Training plans aren't personal enough.** Services like Garmin Coach adapt a plan to you, but build it around one main goal. I have three for 2027: an Olympic triathlon, a HYROX and a half marathon, with strength training all year. They compete for the same hours and the same recovery.

This project plans for all of them together. AI turns sports science and my own Garmin data into one season plan, and the dashboard shows what to do today and how each week compares with the plan.

**Stack:** Python 3.12+ · Streamlit · pandas · Altair · SQLite · Pydantic · pandera · Garmin Connect Personal API · uv · GitHub Actions · pytest, Ruff, Pyright and import-linter

<img src="docs/this-week.png" width="640" alt="The This week page: today's swim and strength session, hours done per sport, and the result of each session this week">

*The This week page, with made-up data.*

## How it works

```mermaid
flowchart LR
    research["Sourced<br/>research notes"] --> plan["Season plan<br/>AI drafts,<br/>I approve"]
    goals["My goals<br/>and hours"] --> plan
    garmin["Garmin data<br/>in SQLite"] --> plan
    plan --> dash["Dashboard<br/>plan and<br/>results"]
    garmin --> dash
```

1. **Research.** Claude and I collected studies on each sport, and on combining them, into [short notes](knowledge/README.md). Each conclusion says how strong its evidence is.
2. **Plan.** Claude drafted a season from those notes, my goals, the hours I have and my recent training. I decide what goes in.
3. **Train.** The watch records, and the sync copies the activities and daily health data into a local database.
4. **Compare.** The dashboard matches what I did with what was planned.
5. **Adjust.** Once a week, Claude reads the facts about the last week, asks how it felt, and suggests changes to the plan. I approve each one.

| Page | What it answers |
|---|---|
| **This week** | What do I do today? What is done, missed or still to do this week? |
| **Goals** | Am I keeping up with the season plan? How far away is each race, and how close is my recent training to its distances? |
| **Metrics** | How are my sports balanced, and how are load and recovery developing? |

The AI works on the research, the plan and [the weekly review](.claude/skills/weekly-review/SKILL.md), outside the app. The app itself makes no AI calls: its numbers come from tested code.

## Engineering highlights

- **Sessions sized from a weekly budget.** I set hours per sport, and the code divides them into sessions that add up to the plan. A long run that doesn't fit its week is rejected with an explanation.
- **Matching that allows for real life.** A session done on another day still counts. Training goes to the session it fits best by day and length, and a race doesn't tick off a workout I skipped.
- **Advice with a source.** The page warns when today's planned run is more than 10% longer than my longest of the last 30 days, a limit taken from [a study of 5,205 runners](knowledge/combining.md#build-up-single-runs-slowly).
- **Missing is not zero.** A day without the watch is a gap, not a bad night's sleep. A session since the last sync is "Not synced yet", not "Missed".
- **A sync that can be interrupted.** It resumes without leaving holes, picks up late uploads and edits, and deletes an activity only after Garmin confirms that it is gone.
- **Boundaries are enforced, not just described.** Lint rules keep Garmin, SQL and the interface in the modules that own them, and CI checks which folder may import which.
- **Tested offline.** More than 270 test cases use made-up data and a fake Garmin client. Some try random input, to find what nobody thought of. CI runs them on two Python versions, with linting, format and type checks.

## Design decisions

| Decision | Why |
|---|---|
| AI drafts the plan, code does the math | Totals and limits have to be right every time, and can be tested |
| No change to the plan without my approval | I know how my body feels, and the data doesn't |
| Garmin's official API | It is read-only and needs no unofficial login |
| SQLite on one machine | One user and one sync a day don't need a database server |
| Health data and plans stay out of git | The code is public, my data isn't |

## Project layout

```text
knowledge/          the research notes behind the plan
src/fitness_dashboard/
  garmin/           adapter for Garmin's API
  ingestion/        what to fetch, and what to do with the answer
  store/            the database, Garmin's records and the tables loaded from it
  planning/         the season plan, its sessions and the races
  analysis/         every calculation, and how training compares with the plan
  export/           workout files for the watch
  dashboard/        pages, sections and charts
```

[AGENTS.md](AGENTS.md) and [REVIEW.md](REVIEW.md) hold the design and review rules that the AI coding agents follow in this repository.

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
