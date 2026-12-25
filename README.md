# fitness-dashboard

A personal dashboard that turns my Garmin data into training decisions for three 2027 goals:

- **Half marathon** (yearly)
- **HYROX**: 8 × 1 km runs, each followed by a workout station
- **Olympic triathlon**: 1.5 km swim, 40 km bike, 10 km run

Status: planning. No code yet.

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

## Proposed plan

1. **Prove access**: create a key, pull recent data, record what is missing and how far back it goes.
2. **Sync**: a daily job that stores raw responses and FIT files locally, with a SQLite database on top.
3. **Dashboard**: race countdowns, weekly volume by sport, training load, recovery trends.
4. **Race views**: half marathon pace, HYROX runs and stations, triathlon splits and brick sessions.
5. **Weekly review**: a summary with suggested adjustments, optionally written by an LLM.

## Setup

1. Copy `.env.example` to `.env`, which git ignores.
2. Create a [Garmin Personal API key](https://connect.garmin.com/app/settings/personalApiToken)
   and set it as `GARMIN_PERSONAL_API_KEY` in `.env`.

## Privacy

This repository is public. Health data, FIT files and API keys stay out of git, including in tests,
screenshots and examples.
