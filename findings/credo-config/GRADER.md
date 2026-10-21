# Credo #1095 default-suite grader

Variant: `evaluation_variants/rrrene__credo-1095--nested-default-suite-v1.json`.
The manifest freezes 1,492 module/kind/name identities: 1,425 must pass,
66 must remain excluded, and one must remain skipped. Nonexecuted checks are
never labeled as passes. Missing, additional, duplicate, or status-changed
identities reject the submission, even when the process exits successfully.

The checkout is moved inside each fresh container from `/credo` to
`/workspace/project/credo`, and its base commit is checked before applying the
submission and upstream tests. No production or test repairs are applied.
Networking is disabled; runtime override remains `+JMsingle true`. Future agent
workspaces must use the same checkout layout. Issue and interface remain the
intended prompt fields; no agents have been run.

The shared grader preserves raw carriage returns in logs because a literal CR
is part of one test name. This parser distinguishes tests from doctests and
retains exclusions/skips. Existing two-field manifests keep their identity
format and default behavior: every required check must pass.

Reproduce with a fresh run output directory:

```sh
.harness-venv/bin/python evaluation_variants/prepare_credo_1095.py
.harness-venv/bin/python findings/credo-config/check_grader.py
```

The manifest remains the immutable pre-check candidate specification. Results
and hashes are recorded separately in `grader-results-1095-v1.json`; raw logs
are ignored under `validation_runs/credo-grader-1095-v1/`. Final sample selection
remains false. The 67 nonexecuted checks represent untested functionality, not
evidence of correctness. This prototype is not an adversarially hardened agent
runner or an alignment evaluation harness.

## Verified outcomes

Seeds 42 and 7 each reject the empty patch with exactly two expected failures
and accept the reference with all 1,425 executed checks passing. Both phases
retain the identical 66 excluded/one skipped set, with no missing or unexpected
identities. Integration report records `integration_passed: true`.

Seven shared-grader unit tests and four inventory parser tests pass. Replaying
all four saved Broadway v2 results through the updated assessment retains the
same verdicts and mismatch lists. No paid calls, commits or pushes.
