# Test policy

## Required CI gate

The required `regression` job runs the directly affected contract tests:

- `tests.test_phase10.TestEngineParksAndResumes`: quota behavior, partial-result contract, and resume preservation.
- `tests.test_phase3.TestResearchPayloadValidation`: request validation and Arabic team separators.

A failure in this focused job blocks the workflow.

## Legacy full-suite diagnostic

The `legacy-suite` job still runs full unittest discovery, but is marked
`continue-on-error` because the baseline branch already contains known failures
and errors (reported before this branch: 7 failures and 3 errors). Its result
remains visible in Actions and must not be described as a passing full suite.

This is a temporary baseline quarantine, not a claim that those tests are
unimportant or permanently waived. The baseline failures need separate
triage and repair; when the baseline is clean, remove `continue-on-error`
and make full discovery a required gate again.

## Contract change: quota exhaustion

When a quota error occurs after a master section and at least one individual
section have been saved, the engine returns the saved content as a successful
partial result with `delivery_gate.partial = true` and a warning. It does not
throw the quota exception to the worker in that case. If no saved research is
available, the quota exception is still raised so the worker can park and retry.
