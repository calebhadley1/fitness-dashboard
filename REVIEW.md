# Review guidelines

Report a finding only with a file and line, a concrete failure or cost, and the smallest fix. "No findings" is a valid result. See `AGENTS.md` for intended use and design rules.

## Correctness

- A failure must not pass silently. Syncs are unattended, so the page has to show when its data is old.
- One bad record must not stop the rest.
- Bad, empty or partial responses must not destroy stored data.
- Check the numbers: units, time zones, week boundaries, double counting, and missing values treated as zero. A wrong number that looks right is the worst bug this project can have.

## Privacy and security

- No secrets, health data, race plans or locations in code, logs, tests, screenshots or PR text.
- The page must not be reachable from other machines while it has no login.
- Treat API responses as untrusted, especially anything sent to a model. Activity names and notes must not be able to change instructions or trigger actions.
- Flag each new dependency and say why it is needed.

## Architecture

- Check the change against the Design section of `AGENTS.md`. Breaking one of its rules is an important finding, not a nit. The cost to report is what the next change of that kind would have to work around.
- Check whether the change copies an existing pattern that breaks those rules, not only whether it matches the code around it.
- For each class the change adds or grows, say its job in one sentence. If that needs an "and", or a fix added a second job to it, report it.
- Is this the simplest design that serves the intended use?
- Flag layers, options and abstractions with only one use and no planned second one. The job classes and the `garmin/`, `models/` and `dashboard/` folders are deliberate.
- Flag new lint exemptions and type-check ignores without a stated reason.

## Code

- Each module, class and function has one clear job. Keep fetching, storage, calculation and display apart.
- Flag custom code that a well-known library or the standard library already covers.
- Flag handling for conditions that cannot happen. Validate at the edges: config files and API responses.

## Page

- A chart must not mislead: gaps stay visible, one y-axis per chart, a sport keeps its color, and color is never the only cue.
- Text states facts from the data. Flag advice or judgment the data does not support.

## Tests

- A behavior change needs a test that would fail without it.
- Unit tests for calculations, with expected values worked out by hand. Integration tests for the path from a fake Garmin client to SQLite.
- Failure paths count: errors, empty and malformed records, interrupted syncs.
- Flag tests that only repeat the implementation.
