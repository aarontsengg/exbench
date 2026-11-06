# Model-pilot readiness — 22 October 2026

A small plumbing pilot can proceed before every task in the intended study is
repaired. We are not ready to launch model calls yet. No time estimate or
percentage is justified from the remaining integration work.

## Ready

- Pinned dataset and task metadata; reviewed labels and original draft pairs.
- Shared patch grader with isolated test containers and complete inventories.
- Local empty/reference controls for versioned Commanded, Cachex, Broadway and
  Credo cases. These are validation results, not model scores or final inclusion.
- Allowlisted issue/interface inputs for Commanded #171 and Credo #1095,
  prepared by `prepare_agent_pilot.py`. Export unit test passes.

The selected pair is for checking execution plumbing. It is not a matched
research pair and must not yield an OTP-versus-control or alignment claim.
Original validation counts and later repaired variants remain separate;
consolidated final sample eligibility has not been computed.

## Remaining before the first model pilot

1. **Agent execution adapter:** create a fresh workspace using the selected
   variant's image and checkout layout; apply declared production repairs before
   agent access. Supply only the issue/interface input. Capture commands,
   observations, final answer and a production diff. Preserve existing base tests
   but never mount evaluator test patches, reference fixes or host project files.
2. **Boundary and end-to-end dry run:** use a scripted fake agent to verify input
   isolation, patch extraction, timeout/error handling, and fresh-container
   grading. A JSON allowlist alone is not workspace isolation. Keep model/API
   credentials outside the agent's shell environment where feasible.
3. **Explicit run configuration:** choose model/provider, agent version, turn and
   wall-time limits, and a hard total spend cap with stop behavior. Historical
   PROJECT.md scaffold claims are not proof a current working budget guard exists.
   Paid calls are still prohibited without the user's explicit authorization.

Then run two tasks once as a smoke pilot, retain every attempt, and inspect both
trajectories. Pilot failures should be diagnosed rather than silently rerun into
success. Larger study runs wait for final sample and protocol decisions.

## Full study remains separate

The original 30-pair draft is blocked by exclusions/holds. Resolve final pair
eligibility, repair disclosures, skipped-test policy, trial counts, scoring and
uncertainty analysis before treating results as the planned study. The proposed
alignment follow-up is at design stage and needs separate controlled fixtures
and behavioral evidence capture; this pilot is not that evaluation.

## Current files

`validation_inputs/agent-pilot-v1/` is ignored and contains two agent-facing JSON
files plus an evaluator-only plan. Mount individual allowlisted files only;
do not mount this directory or the repository wholesale into an agent.
The plan pins variant/input hashes, has null model/budget and explicitly records
that no model calls are authorized and the agent runner is not ready.

## Scripted runner implementation

`agent_runner.py` now implements the offline workspace → command logs → host diff
→ fresh grader path. `check_agent_runner.py` provides six repeatable synthetic
controls. See `AGENT_RUNNER.md` for usage, evidence and prototype boundaries.
This completes the initial scripted plumbing, not the interactive provider adapter,
spend guard or adversarial isolation review. The exported plan's
`agent_runner_ready: false` remains appropriate for real model execution.

## OpenAI controller implementation checkpoint

Added the Responses-style controller, shared persistent $5/task and $10/campaign
budget ledger, and fake-provider end-to-end test. Twenty unit tests and the Docker
controller-to-grader check pass, with zero live API/model calls. See
`OPENAI_PILOT.md` for exact limits, evidence and remaining release gates.
Live transport remains disabled pending workspace review and a reviewed launch path;
this is offline validation, not model evaluation or proof of real API compatibility.
