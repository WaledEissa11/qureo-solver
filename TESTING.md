# Test policy

## Required gate

CI runs the whole suite:

    QUREO_BASIC_AUTH="" QUREO_ALLOW_TUNNEL_NO_AUTH=0 python -m unittest discover -s tests -t .

Every test that runs is blocking. There is no quarantined subset and no
`continue-on-error` job: a red suite means the change does not merge.

## Baseline

Before the `audit/fixes-dec-2026` work the suite had 10 failures and errors on
`master` (6 in `test_phase9`, 2 in `test_task_manager`, 2 in `test_acceptance`).
Those were real defects, not flaky noise:

- `gemini` and `groq` never penalised the shared pacer on a 429, so the app kept
  hammering a rate-limited provider at the same interval until the quota died.
- When every API key was in cooldown the provider failed instantly instead of
  waiting for the soonest key to come back.
- 429 log records dropped the rate-limit headers.
- `recover_interrupted_tasks` marked a stateless running task `failed`, which
  left no resume path, instead of `interrupted`.
- The phase9 failures were one shared-state leak: `_SHARED_KEY_COOLDOWN` and
  `_SHARED_PACER` are module-level, so a 429 in one test left the next test with
  no available key and no HTTP call at all. The tests pass alone and fail in the
  suite because of it.

All of them are fixed. The suite is green as of `d143560`.

## Contract change: quota exhaustion

- A quota error **during a core stage** (before every individual section is
  written) raises `QuotaExhausted`. The worker parks the task as `interrupted`
  and resumes it later. It must never return a research that is missing
  students.
- A quota error **after every individual section is written** (expansion,
  reference regeneration, style pass) returns the finished research with a
  warning and `delivery_gate.partial = true`. Losing a complete research to an
  optional polish step is worse than delivering it short of the word target.

## Notes

- `test_no_open_handle_and_integrity_after_a_writing_run` protects the real
  database. On a fresh checkout there is no real database, so it skips itself
  instead of failing.
- Tests that touch the real database must redirect it first (`acceptance_dbguard`).
