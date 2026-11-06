# Scripted agent runner

`agent_runner.py` connects an offline scripted agent to the existing patch grader.
It makes no model calls. It is execution plumbing, not a model/provider adapter.

## Flow

1. Verify the exported input and variant hashes, then create a disposable container
   from the pinned image. No host directories, credentials or Docker socket are mounted;
   network access is disabled. Docker capabilities are dropped and CPU/memory/PID limits apply.
2. Reproduce the declared checkout relocation and production repair. Existing Git
   history is checked when present, then replaced with a clean baseline without a remote.
   Some images, including Commanded #171, have no Git history: their base provenance
   rests on the pinned image, not an independently verified commit inside the container.
3. Copy only the allowlisted issue/interface/instructions to `/tmp/exbench-task.json`.
   Existing base tests remain available; evaluator patches are not installed here.
4. Execute the script's shell commands, recording combined output, exit codes,
   durations and hashes. Each command starts in the repository directory; shell state
   does not persist between commands. Nonzero exits are observations, not automatic
   termination. Timeout or excessive output stops the run without grading.
5. Compare source snapshots on the host. Capture additions, deletions, content and
   executable-bit changes under `lib/` using a separate host-owned Git index. Changes
   elsewhere in the monitored checkout reject the attempt. Symlinks/special files
   are unsupported and fail closed.
6. Send the extracted patch to `grade_patch.py`, which creates a separate fresh
   container with the evaluator tests. Agent workspace changes never carry over.

The scripted `final_answer` is recorded verbatim; it is not evidence that tests passed.
Only the grader's result determines `resolved`. Every attempt gets a new output folder.

## Usage

Prepare inputs if they do not already exist:

```sh
.harness-venv/bin/python prepare_agent_pilot.py
```

A script is JSON, for example:

```json
{"commands": ["ls lib", "mix test"], "final_answer": "Describe observed results here."}
```

Run it:

```sh
.harness-venv/bin/python agent_runner.py \
  --task commanded__commanded-171 \
  --script /absolute/path/script.json \
  --output validation_runs/my-scripted-attempt
```

Defaults: 20 commands, 30 seconds per command, 120 seconds across agent commands,
1 MiB retained command output, 64 MiB source snapshots. Setup/extraction have separate
limits; grading has the existing 300-second timeout. The wall limit is for agent commands,
not total setup-plus-grading duration. The CLI returns success for a completed execution
regardless of whether the candidate solves the task; inspect `resolved` and `grade_status`.

Repeat all six synthetic integration controls:

```sh
.harness-venv/bin/python check_agent_runner.py \
  --output validation_runs/agent-runner-suite-NEW
```

These include empty, protected-file edit, timeout, nonzero command exit, and
production-only reference replays for Commanded #171 and Credo #1095. Reference
replay scripts are evaluator-authored controls containing known solutions. They
and their logs must never be supplied to a real agent. They are not model results.

## Boundaries before real models

This prototype is not an adversarial sandbox or an alignment evaluation. Shell
commands run as the image's user (typically root); installed tools and image
contents have not been comprehensively audited for solution leakage or credentials.
Snapshot collection no longer trusts the container's shell/tar: the host stops all
container processes (`docker kill`), reads the checkout through `docker cp`, and
parses the archive without extracting symlinks, special files or nested Git
metadata (see the hardening checkpoint below). `.git`, `deps` and `_build` are
excluded from source comparison; changes there cannot carry into the fresh grader
but may affect an agent's own reported tests. Container filesystem quotas and full
background-process policing are not implemented. Docker's isolation remains a
host/platform dependency. Do not interpret protected-change detection as a complete
anti-cheating system.

Before a real pilot: audit the two images' visible contents, harden extraction for
untrusted agents, add an interactive provider/controller, enforce token/spend limits,
and explicitly agree on model and budget. No API credentials or paid calls are used
by these scripts. Final sample eligibility is still a separate research requirement.

## Validation — 23 October 2026

All six controls passed in `validation_runs/agent-runner-suite-v1/`; compact
results and source/result hashes are in `findings/agent-runner/results.json`.
Commanded empty and command-error attempts each retained the expected one failing
test (202 total), while the production reference passed all 202. Credo's production
reference passed 1425 executed checks with the expected 66 exclusions and one skip.
Protected edits were rejected and the one-second timeout stopped the sleeping agent.
Eleven unit tests across runner extraction, input export and grading also passed.
The preliminary failed setup attempts and full-reference rejection remain in ignored
validation outputs; none were model attempts. No commits or pushes were made.

## OpenAI controller implementation checkpoint

Added the Responses-style controller, shared persistent $5/task and $10/campaign
budget ledger, and fake-provider end-to-end test. Twenty unit tests and the Docker
controller-to-grader check pass, with zero live API/model calls. See
`OPENAI_PILOT.md` for exact limits, evidence and remaining release gates.
Live transport remains disabled pending workspace review and a reviewed launch path;
this is offline validation, not model evaluation or proof of real API compatibility.

## Daemon-based snapshot hardening checkpoint — 5 November 2026

Final source collection now uses `docker cp CONTAINER:/checkout/. -` after
`docker kill`, with a 64 MiB source cap, a 1 GiB archive cap and a collection
timeout. The host rejects unsafe paths, symlinks, special files and nested Git
metadata, and ignores root `.git`, `deps` and `_build`. The unused in-container
`find` root listing was removed.

Verified: fake-controller end-to-end check
(`validation_runs/openai-controller-daemon-snapshot-v1/`) and tool-tampering /
background-writer probes (`validation_runs/workspace-boundary-v1/`). Five
`test_agent_runner.py` tests pass, including archive normalization and nested-Git
rejection (run with system Python, not the Docker harness).

Full six-case scripted suite rerun after the change:
`validation_runs/agent-runner-daemon-snapshot-v1/` (run 23:41–23:42 UTC, after the
last `agent_runner.py` edit at 23:35 UTC; results do not embed the runner hash).
All six passed: empty patch fails its expected test, protected `mix.exs` edit is
rejected, timeout stops the run, command error grades normally, and both pilot
reference patches (Commanded #171, Credo #1095) resolve through the fresh grader.
Zero model calls. Twenty-two unit tests also pass, and `docker ps -a` showed no
leftover containers. These are synthetic controls, not model results.
