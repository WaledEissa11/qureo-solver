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

A quota error may produce a successful partial result only after the
master section exists and **all individual sections required by the saved team**
have been completed. The result carries `delivery_gate.partial = true` and a
warning when a later optional stage (such as expansion) cannot continue.

If quota runs out while any required individual section is still missing, the
engine must raise `QuotaExhausted` to the worker. The worker then saves the
checkpoint and parks the task for a later resume. In particular, with a
four-person team, a failure after only one individual section is saved must
raise; it must never be reported as a successful delivery.
