# fitness-dashboard

A personal dashboard that turns my Garmin data into training decisions for three 2027 goals:

- **Half marathon** (yearly)
- **HYROX**: 8 × 1 km runs, each followed by a workout station
- **Olympic triathlon**: 1.5 km swim, 40 km bike, 10 km run

Status: the sync and three pages work: This week, Goals and Metrics. The sync is started by hand until the cloud setup runs it daily. Race-specific views come next.

## What it should answer

1. Am I on track for each race?
2. Is this week's mix of run, bike, swim and strength right for the next race?
3. Am I recovered enough to train hard today?

## Data source

Garmin's official [Connect Personal API](https://developer.garmin.com/gc-developer-program/personal/personal-api/),
through its [Python client](https://github.com/garmin/connect-personal-api-python).

- Read-only, my own data, personal and non-commercial use.
- Covers activities and their FIT files, sleep, HRV, heart rate, Body Battery, VO2 max and more.
- Does not cover everything Garmin Connect shows, so some metrics are calculated here.
- Keys expire after at most one year. Rate limits exist but are not published.

## Plan

1. ~~Prove access~~: done. Activities go back to the start of the account.
2. ~~Sync~~: done. New data goes into a local SQLite database.
3. ~~Pages~~: done. Goals has the races and the recent training in their sports. Metrics has balance across sports, load and recovery.
4. ~~Plan~~: done. A season plan based on sourced notes in [knowledge/](knowledge/README.md), and a page with the sessions for today and each week, compared with what was done.
5. **Race views**: half marathon pace, HYROX runs and stations, triathlon splits and brick sessions.
   This is when FIT files get downloaded.
6. **Weekly review**: a summary with suggested adjustments, optionally written by an LLM.

## Setup

You need [uv](https://docs.astral.sh/uv/).

1. Run `uv sync`.
2. Copy `.env.example` to `.env`, which git ignores. Create a
   [Garmin Personal API key](https://connect.garmin.com/app/settings/personalApiToken)
   and set it as `GARMIN_PERSONAL_API_KEY` there.
3. Copy `races.example.toml` to `private/races.toml`, also ignored, and set your races.
4. Copy `plan.example.toml` to `private/plan.toml`, also ignored, and set your weekly hours and sessions. This week compares them with what you did.

## Use

| Command | What it does |
|---|---|
| `uv run fitness-dashboard sync` | Fetch new data. The first run gets every activity and a year of daily health. |
| `uv run fitness-dashboard sync --since 2022-01-01` | Also fetch daily health back to an earlier day. |
| `uv run fitness-dashboard show` | Open the dashboard, visible only to this computer. |

The checks to run, the design rules and the review guidelines are in [AGENTS.md](AGENTS.md) and [REVIEW.md](REVIEW.md).

## Privacy

This repository is public. Health data, FIT files and API keys stay out of git, including in tests,
screenshots and examples.
