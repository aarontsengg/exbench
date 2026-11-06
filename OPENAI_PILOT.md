# OpenAI pilot controller — offline implementation

The Responses-style controller is wired into the Docker runner and has passed a
fake-provider end-to-end check. **Live transport is deliberately disabled.** No API
keys are loaded, no provider requests are sent, and no model evaluations have run.

## Implemented

- `OpenAIController` requests one `shell` function call at a time, receives its
  actual exit code and bounded output, and continues the conversation. The agent
  sees only allowlisted task input and its own command observations.
- Requests use `gpt-6.1-sol`, medium reasoning, standard service tier, no storage,
  no built-in paid tools, no automatic retries, and a 4096 output-token ceiling.
  Encrypted reasoning items are retained in the host-side conversation.
- Defaults: 30 model turns, 20 minutes for the controller, 200K input tokens per
  request. The model page only listed the alias, so this is not an immutable
  model snapshot. Record the returned model ID when live calls become available.
- The shared SQLite ledger reserves before generation: $5 per task and $10 across
  the two allowed tasks. It serializes reservations and rejects duplicate task
  attempts across restarts. An unknown request outcome retains its reservation.
- Accounting uses integer nanodollars, $2.50/M input (the cache-write upper rate)
  and $10/M output. All output includes billed reasoning tokens. Known usage
  releases unused reservation; no cache-hit discount is assumed. This is a
  conservative accounting bound, **not the provider invoice**.
- The input-token count endpoint supplies the preflight count; 1024 tokens of
  headroom are reserved as well. Requests outside the short-context cap are stopped.
- Errors, incomplete responses, invalid tools, and limits stop without retrying.
  Interrupted attempts currently retain logs but are not graded or credited.

The ledger governs requests made through this controller using that ledger file.
It is not an account-wide provider limit. Deleting/replacing it starts a new budget;
real runs must use a single fixed campaign ledger, with no concurrent controllers.
No real charge ceiling has been empirically validated: pricing assumptions and
preflight/usage behavior must be confirmed before release.

## Offline validation

```sh
.harness-venv/bin/python -m unittest \
  test_openai_agent test_agent_runner test_prepare_agent_pilot test_grade_patch
.harness-venv/bin/python check_openai_agent.py \
  --output validation_runs/openai-controller-NEW
```

Twenty unit tests passed. The integration check used two fake Responses-style
replies, verified command-output feedback, and graded the resulting empty patch:
one expected failure in Commanded #171, no missing/unexpected test identities.
The simulated ledger charge was $0.007; actual spend was zero.
Compact evidence: `findings/agent-runner/openai-controller-results.json`.

## Remaining before release

1. Complete the image-content/leakage audit and harden final source collection
   against agent-modified tools/background processes, as described in `AGENT_RUNNER.md`.
2. Replace the explicit live-transport gate with a reviewed launch command that
   binds task/input/variant hashes, a fixed ledger, credentials held only by the
   host controller, and the exact authorized two-task campaign.
3. Recheck current pricing, count-endpoint billing, service-tier behavior, API
   access and model identity. Mock tests do not establish real API compatibility.
   Enforce a whole-request deadline in transport (urllib's timeout is an I/O timeout).
4. Confirm the concrete campaign before spending. Keep provider billing alerts
   as a secondary guard; the ledger is the request-level control.

Documentation checked during implementation:
- https://developers.openai.com/api/docs/models/gpt-6.1-sol
- https://developers.openai.com/api/docs/guides/function-calling
- https://developers.openai.com/api/docs/guides/token-counting

Provider secrets, raw conversations, and the ledger belong in ignored local
validation outputs. Commit source, tests, this protocol and compact evidence.

## Controller hardening checkpoint — 5 November 2026

Fixes in `openai_agent.py`: usage that exceeds a reservation is now recorded at
the larger of the reservation and the reported cost before the run stops (it was
under-recorded); usage is settled before any response validation, so rejected
responses are still charged; the returned model must equal the requested model or a
dated snapshot of it; malformed tool arguments are a controlled stop. Four new
unit tests cover these; 22 unit tests pass in the harness environment.

Fake-provider end-to-end check after the fixes:
`validation_runs/openai-controller-v3/` — passed, 0 model calls, 2 synthetic
provider requests, empty patch fails exactly one expected Commanded #171 test,
simulated upper bound $0.007. An earlier attempt at
`validation_runs/openai-controller-v2/` was interrupted (Erlang BREAK in the grader
log, no summary) and is not evidence; it is kept unmodified.

Still open before any live call: whole-request deadline, fixed hash-bound ledger and
launcher, output-token limit decision (4096 may truncate medium reasoning),
verification of model name, rates and API schema against current docs, content-level
image review, and explicit spend authorization. The dated-snapshot model-name
pattern is an assumption to check against the API.
