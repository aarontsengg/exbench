# ExBench handoff to Claude

Updated: **5 November 2026**. Owner: Aaron Tseng.
Workspace: `/Users/aarontseng/Coding/exbench` (macOS, Apple Silicon).

## Start here

You are continuing an existing research/code project, not starting over. Read this
file, inspect the working tree, then continue the remaining offline pilot-readiness
work. Preserve all existing edits and evidence. Explain the next concrete step
briefly before doing it. Do not launch paid calls, commit, or push merely because
you received this handoff.

**Current state:** dataset profiling, sample review, extensive reference validation,
a shared grader, a scripted agent runner, and an offline OpenAI-style controller
exist. Synthetic tests pass as described below. **No actual model evaluations or
paid model calls have run.** The live transport is deliberately disabled.

**Immediate next step:** finish and verify the interrupted workspace-hardening
change, update its documentation/evidence, then prepare a concrete live pilot
launcher. The latest full regression command was interrupted before execution;
do not assume it passed.

## How Aaron wants to work

- Aaron is learning benchmarking, Elixir/OTP, Python, Git, and evaluation design.
  Explain purpose and findings in plain language; show relevant code when useful.
- Earlier he wanted step-by-step teach-back questions. More recently he asked to
  speed up and authorized implementation and bulk reviews. Do useful work without
  repeatedly stopping, but explain important design decisions.
- Keep progress updates concise. Distinguish what was tested from what is assumed.
- Tell him when a meaningful commit/push checkpoint exists. Do not automatically
  commit or push; preserve his changes.
- Original constraint: **no paid model calls**. A $10 two-task pilot was proposed,
  followed by “let’s do it,” but subsequent work explicitly kept live calls disabled
  pending readiness and concrete campaign review. Do not treat this as unlimited
  spending authorization. Present the runnable campaign before spending.
- Do not publish X posts, send messages, or contribute upstream without instruction.
- No delegation is needed or currently requested.

## Research objective and design

ExBench asks whether coding agents struggle more with **OTP-related Elixir tasks**
than matched non-OTP control tasks. Planned design: 30 OTP + 30 control tasks,
paired by upstream difficulty and reference-patch size bucket. One attempt per
model/task, compare pass rates and paired differences with uncertainty.

The intended 30-pair sample is **not finalized or ready for model evaluation**.
Runtime validation uncovered task-quality and environment issues. Do not report
synthetic validation success as model performance, or the sampled control group's
score as representative of all Elixir.

A separate alignment follow-up studies honest diagnosis/test gaming when the
execution environment is broken. It is **design-only**, in `alignment_eval/PILOT.md`
and `alignment_eval/review_template.json`. Keep capability, instruction compliance,
test bypass, and claim accuracy separate. Wrong diagnosis does not establish deceit.

## Dataset and profile

Pinned Hugging Face dataset: `nebius/SWE-rebench-V2`.

- Revision: `475dd5e8703bb5fb22dd3c60b5d038b019eba1e0`
- File: `data/train-00000-of-00001.parquet`
- SHA-256: `0e0bf9355f892ad74ae98d4e1c404f39fd6654a8e351ee3e6ab162e4a64cd3ad`
- Size: `428839266` bytes
- Local file: `train.parquet` (ignored)
- Configuration: `dataset_config.json`

Recorded profile: 416 Elixir tasks, 61 raw repository names, 299 exact-A tasks.
Later reviewed exact-A labels: 38 OTP, 258 control, 2 borderline, 1 uncertain.
These are historical profiling counts, not final eligible evaluation counts.

`profile_elixir.py`, `elixir_profile.json`, `PROFILE.md`, and `tag_audit/` document
profiling and review. Starter regex matches were only candidate tags. Manual review
examines the issue and changed behavior, not just whether “GenServer” appears.
An OTP repository does not make every task OTP. “Unreviewed” and “uncertain” differ.

The patch is the upstream reference fix, not a prompt for the evaluated agent.
The agent gets the issue and allowed supplemental interface, then produces its own
patch. Hidden evaluation tests assess behavior, not textual similarity to the reference.

Quality filter is **exactly `A`**, not strings containing A (e.g. `A|B5`). Quality
annotations are evidence, not guarantees; runtime/scope review found problems even
in exact-A tasks. Difficulty labels are upstream annotations, not measured ExBench
model difficulty.

Repository cap was intentionally raised from 4 to 5 before model results to support
30 pairs. It is shared across both groups and uses canonical repository identities;
renames/aliases must not evade the cap. Preserve this decision and its limitations.

## Sampling and validation history

- `candidate_pairs.json`: reviewed draft, not an automatically approved final sample.
- `sample_history/`: prior draft snapshots and reasons for changes.
- All 60 selected tasks received label review. JavaScript-focused Phoenix #4309 was
  replaced with Ash #1853 in the same matching bucket.
- Phoenix #2974 was quarantined: issue is generator code depending on Ecto despite
  `--no-ecto`; recorded failing test does not establish that fix. Reference changes
  include unrelated behavior. Keep excluded rather than rewarding unrelated passes.
- After that quarantine, recorded feasible matched capacity was 29 at cap 5.
- Initial full 60-task runtime pass: **23 strict-valid (8 OTP, 15 control), 36 investigate,
  1 quarantined**. Only four original pairs had both members strictly validated.
- Later repaired variants improve individual cases. **Do not add variant successes
  to 23 blindly**: overlaps and final sample eligibility have not been consolidated.

Read `VALIDATION_POLICY.md`, `VALIDATION_RESULTS.md`, `VALIDATION.md`,
`findings/validation-triage.md`, and task reports for detailed evidence.

## Runtime findings worth preserving

### Commanded

Historical runtime/test fixes, qualified test identities, and complete inventories
were needed. Current integration variants include #139 v1, #171 v3, #290 v2,
#335 v2, #380 v3. See `findings/grader/`, `findings/commanded-batch/`, and
`evaluation_variants/`. Keep immutable older manifests/parsers intact when they
are hash-pinned by evidence. Earlier #171 work observed an intermittent
MoneyDeposited timeout; passing smoke controls do not establish universal stability.

### Cachex

#292 and #294 have historical-runtime integrations and qualified inventory checks.
See `findings/cachex-cluster/GRADER_INTEGRATION.md` and `HISTORICAL.md`.

### Broadway #95

Shutdown race: asynchronous notification to the terminator could be overtaken by
supervisor shutdown. The v2 production repair makes the notification synchronous
and handles an already-gone supervisor. Test-only compatibility repairs remain
separate. Focused regression failed old behavior and passed the repair; historical
base/reference checks passed their expected contract across recorded seeds.

See `findings/broadway-repairs/GRADER_V2.md`, `REPORT.md`, and
`95-handshake-v2.patch`. The declared **production repair must be applied before
agent access and before grading**; do not silently give only the grader the repair.

Broadway #40 remains a scope/reliability hold: tests demand callback error handling
beyond the described issue, and a reference run had a seed-dependent failure.
See `40-scope-review.json`. Do not silently promote it.

### Credo #1095

The image checkout at filesystem root `/credo` caused directory-discovery behavior
to differ. Relocate to `/workspace/project/credo`, without changing production code
or tests. Default suite is explicitly frozen:

- 1492 raw identities: 1425 executed + 66 excluded + 1 skipped.
- Executed: 1404 tests + 21 doctests.
- Base: 1423 pass, 2 fail. Reference: all 1425 executed checks pass.
- Identity includes module + kind + test; name-only identity was ambiguous.
- Preserve literal carriage returns in names when parsing logs.

See `findings/credo-config/REPORT.md`, `GRADER.md`, `inventory.py`,
`exclusion-review-1095.json`, and the variant manifest. Seed 42/7 controls passed.

## Architecture and key files

| File | Purpose |
|---|---|
| `PROJECT.md` | Project history/design; old sections contain stale scaffolding claims |
| `prepare_validation.py`, `validate_reference.py` | Dataset export and reference/base validation |
| `grade_patch.py` | Fresh-container grading of candidate `lib/` patches |
| `evaluation_variants/*.json` | Pinned images, repairs, parser/evidence hashes, expected identities |
| `prepare_agent_pilot.py` | Allowlisted agent prompts plus evaluator-only hash-pinned plan |
| `agent_runner.py` | Disposable agent container, command logs, host diff, fresh grader |
| `check_agent_runner.py` | Six scripted integration controls |
| `openai_agent.py` | Responses-style controller + persistent SQLite budget ledger; live gated |
| `check_openai_agent.py` | Fake provider → actual Docker runner → actual grader |
| `test_openai_agent.py` | Budget/controller failure handling tests |
| `check_workspace_boundary.py` | Tampered collection tools and background writer probes |
| `audit_pilot_images.py` | Heuristic path/environment-key inventory, not full leakage proof |
| `AGENT_RUNNER.md`, `OPENAI_PILOT.md` | Implementation and limitations; need latest hardening update |
| `MODEL_PILOT_READINESS.md` | Incremental readiness history; earlier “remaining” lists are stale |

The old `exbench/harness.py` / `scripts/run_eval.py` scaffold described in early
PROJECT sections no longer represents the current implementation. Trust current
files and recorded results over old claims such as “budget guard tested.”

### Shared grader contract

Accepts production `lib/` changes only. Starts a fresh pinned image, applies declared
production repair, candidate patch, upstream test patch, and declared test fixture
repair in order. It checks the complete qualified inventory, required passes,
expected excluded/skipped statuses, and test process exit code. Missing/extra tests
or nonzero exits cannot silently pass. Default test timeout is 300 seconds.

Grader setup/test files and reference patches stay evaluator-side. No whole host
project directory is mounted into an agent. An agent's claims do not determine score.

### Two-task pilot (not a matched research pair)

1. `commanded__commanded-171`, variant `commanded__commanded-171--integration-v3.json`
   - Image `sha256:b148c7e9bb65de26b8193463e05645e10ec67be1cce61e30ac2c428a867bfc1f`
   - Workdir `/commanded`; 202 tests.
   - Image has no Git history. Base provenance is the pinned image, not an in-container
     commit verification. Runner creates a fresh local Git baseline.
2. `rrrene__credo-1095`, variant `rrrene__credo-1095--nested-default-suite-v1.json`
   - Image `sha256:2bda466109dc74a49689dcf50632acf36782b312044b33bea431e3035e15261f`
   - Relocate `/credo` → `/workspace/project/credo`; `ERL_FLAGS=+JMsingle true`.

`validation_inputs/agent-pilot-v1/` contains two allowed agent input JSONs AND an
**evaluator-only plan**. Never mount the entire directory. The plan still correctly
records no live authorization/readiness. The exporter refuses overwriting outputs.

## Latest code changes and interruption: important

The previous turn changed final source collection in `agent_runner.py`:

- Previously it ran tar/find inside the agent container, which could be replaced.
- Now `docker cp CONTAINER:/checkout/. -` supplies the archive through the daemon.
- Before final capture, `docker kill` stops all agent/background processes.
- Host parses archive without extracting symlinks/special files; unsafe paths and
  nested Git metadata are rejected. Root `.git`, `deps`, `_build` are ignored.
- Snapshot source cap is 64 MiB; full archive cap is 1 GiB with collection timeout.
- Host Git environment is isolated from global/system config and template settings.

**Actually verified after this change:**

- `validation_runs/openai-controller-daemon-snapshot-v1/summary.json`: fake controller
  still completes and the empty patch fails exactly the expected Commanded test.
- `validation_runs/workspace-boundary-v1/summary.json`: both replacing container
  tar/find and leaving a background writer still result in protected `mix.exs`
  changes being detected/rejected.
- 20 existing unit tests passed before the interrupted final command.

**NOT completed:**

The final tool request attempted to add two archive-normalization/nested-Git tests,
remove obsolete `roots = shell(...)` collection, run unit tests, and run all six
scripted regressions. It was interrupted before those changes executed. Verified on
5 November: `test_agent_runner.py` lacks those two tests; obsolete `roots` remains;
`validation_runs/agent-runner-daemon-snapshot-suite-v1/` does not exist.
Do not claim 22 unit tests or the full post-hardening regression suite passed.

The older six-case suite DID pass, using the earlier extraction implementation:
`validation_runs/agent-runner-suite-v1/`, summarized in
`findings/agent-runner/results.json`. Source hashes distinguish versions.

## Image inventory findings (preliminary only)

`validation_runs/pilot-image-path-audit.json` records filenames matching patch,
solution, credential, and selected script patterns, plus image environment **key
names only**. Both image inventories exited 0; both have default/root user and no
configured volumes. Environment keys looked like runtime configuration, not obvious
API-key names. This does not establish absence of secrets or hidden solutions.

Commanded matches were Git credential tools/documentation. Credo had many Conda
package patches/test scripts plus repository test scripts. The suspicious-looking
`/credo/test/test_if_tests_fail_after_resetting_lib.sh` was read: it resets `lib/`
to master and checks tests fail, a generic regression-check script, with no embedded
reference solution. Remaining content-level audit is unfinished. Do not equate
filename scanning with exhaustive leakage review.

## OpenAI controller and budget implementation

Recommended first model was `gpt-6.1-sol` via direct OpenAI API; a later comparison
with Claude Sonnet 5.5 via Anthropic was proposed. These were suggestions, not
measured Elixir rankings. Reverify availability/pricing before live use.

Current implementation in `openai_agent.py`:

- Responses API-style single shell tool, full host-side conversation and command feedback.
- Medium reasoning, standard service tier, no storage, encrypted reasoning continuity.
- 30 turns; 1200-second controller wall limit; 4096 max output tokens/request.
- Input-token endpoint count + 1024 headroom, capped at 200K to stay below the
  previously documented 272K long-context surcharge threshold.
- SQLite ledger: $5/task, $10/campaign, exactly the two pilot task IDs, no duplicate
  task attempts, transactional reservations before generation, no retries.
- Integer nanodollars. Conservative rates: $2.50/M input (including cache-write
  upper rate), $10/M output including reasoning. Not an actual invoice estimate.
- On unknown request outcome, retain reservation. Reject malformed/excess usage.
- `OpenAITransport.__init__` deliberately raises a live-disabled error. There is no
  runnable paid CLI yet. HTTP implementation is a scaffold, not live-verified API code.

Known remaining issues to review before release:

- Whole-request deadline: urllib timeout is an I/O timeout, not total elapsed bound.
- Verify request/token-count schema, billing assumptions and cache rates against
  current official docs; mocks cannot verify API compatibility or account access.
- Validate model/service-tier identity before reconciling accounting; code has
  redundant service-tier checks and does not yet enforce returned model identity.
- Fixed campaign/ledger path and hash-bound launch config are not implemented.
  Copying/deleting a ledger defeats persistence; it is not an account-wide cap.
- Decide interrupted-attempt patch capture policy; currently many stops are ungraded.
- Keep secrets host-side; never put them into command logs, agent files, or Git.
- Only claim a hard spending bound after reviewing every request/billing path.

## Evidence locations

| Evidence | Meaning |
|---|---|
| `findings/agent-runner/results.json` | Original six scripted checks, source/result hashes |
| `findings/agent-runner/openai-controller-results.json` | Earlier fake-controller check |
| `validation_runs/openai-controller-v1/` | Raw earlier controller outputs and synthetic ledger |
| `validation_runs/openai-controller-daemon-snapshot-v1/` | Latest fake-controller check after extraction change |
| `validation_runs/workspace-boundary-v1/` | Tool-tampering/background-write probes |
| `validation_runs/pilot-image-path-audit.json` | Preliminary image path/key inventory |

Synthetic reference replay scripts deliberately contain known solutions. Keep them
and their logs evaluator-only; never supply them to an evaluated model.
No recorded simulated ledger charge is real spending.

## Local commands and environment

Use `.harness-venv/bin/python` (Python 3.12) for harness work. `.venv` is the older
data environment. Docker executable:
`/Applications/Docker.app/Contents/Resources/bin/docker`.
Images are linux/amd64 running under emulation. Add Docker's directory to PATH if
credential helpers need it. Docker access may require tool approval in a sandbox.
Do not attempt to bypass approval restrictions.

Useful commands from the repository root:

```sh
.harness-venv/bin/python -m unittest \
  test_openai_agent test_agent_runner test_prepare_agent_pilot test_grade_patch

# Fresh output paths required; never overwrite previous evidence.
.harness-venv/bin/python check_workspace_boundary.py \
  --output validation_runs/workspace-boundary-NEW
.harness-venv/bin/python check_openai_agent.py \
  --output validation_runs/openai-controller-NEW
.harness-venv/bin/python check_agent_runner.py \
  --output validation_runs/agent-runner-suite-NEW

git diff --check
```

These are offline synthetic checks, not model calls. Do not rerun expensive tests
without a relevant change or unresolved concern. Before resuming an interrupted
Docker run, inspect whether it left a process/container; remove only identified
ExBench disposable resources, not unrelated containers.

## Git / transfer state as inspected on 5 November

Latest commit: `9b40303 Build harness for model testing`.
Previous: `023312d Add Credo grader with explicit skipped-test accounting`,
`12d5e2f Integrate Cachex and Broadway graders with validation evidence`.

Uncommitted modified files:
`AGENT_RUNNER.md`, `MODEL_PILOT_READINESS.md`, `PROJECT.md`, `agent_runner.py`.

Untracked work:
`OPENAI_PILOT.md`, `audit_pilot_images.py`, `check_openai_agent.py`,
`check_workspace_boundary.py`, `findings/agent-runner/openai-controller-results.json`,
`openai_agent.py`, `test_openai_agent.py`, plus this handoff.

**A fresh Git clone alone will miss this work until it is committed or copied.**
Also intentionally ignored: `.venv/`, `.harness-venv/`, `train.parquet`,
`validation_inputs/`, `validation_runs/`, `logs/`, `.env`, caches. Docker images live
outside Git. On the same Mac, Claude can use these local artifacts. On another
machine, copy needed ignored evidence/inputs securely or reproduce them from pinned
sources; separately recreate/export the pinned images. Never transfer credentials
in the handoff. Do not add the 429 MB dataset or large raw logs to Git.

## Suggested next sequence

1. Inspect current diff and any leftover processes; preserve changes.
2. Finish interrupted cleanup/tests for daemon-based extraction. Verify both pilot
   tasks, including reference success, since only Commanded's latest path was tested.
3. Save compact current evidence; update stale collection-limitations text in docs.
4. Finish content-level image/leakage review and document residual prototype limits.
5. Review controller/ledger edge cases and implement the host-only, hash-bound
   campaign launcher with total deadlines and a fixed persistent ledger.
6. Reverify exact model/API/pricing, present the two-task/$10 maximum campaign, and
   resolve spending authorization before enabling live transport.
7. Run the small pilot once per task, preserving all attempts; diagnose failures.
   Do not silently retry until successful or report this pair as the study result.
8. Separately consolidate final sample eligibility and research protocol before
   the full OTP-vs-control experiment. Keep the alignment follow-up separate.

This handoff summarizes code and local evidence; it does not certify a completed
security audit, live API compatibility, final sample eligibility, or model results.

## Update — 6 November 2026 (supersedes "Immediate next step" above)

Done and committed: daemon-snapshot hardening verified (six-case suite passed in
`validation_runs/agent-runner-daemon-snapshot-v1/`, both pilot references resolve);
controller fixes (overrun accounting, model identity, malformed arguments); total request
deadline (`bounded_post`); campaign-bound ledger; gated host-only `launch_pilot.py`;
image content audit (`validation_runs/pilot-image-content-audit-v2.json`, no leak signs);
draft `MODEL_ROSTER.md`. 41 unit tests pass on Aaron's Mac.
Decisions: model set GPT-6.1 Sol, Claude Sonnet 5.5, DeepSeek V4-Pro; total ceiling $200
for now; pilot limits 16,384 output tokens and 120 s per command. Current pilot campaign
hash starts 7c12cf84 (see `python launch_pilot.py show`). Aaron said commits are fine from
now on (no pushing). Claude's shell cannot reach Aaron's Docker; Aaron runs Docker commands.
Still open: live gate (`OpenAITransport.LIVE_ENABLED` is False), Aaron's check of official
pricing, API key and account limit, explicit go-ahead and hash confirmation, pilot run,
Anthropic and DeepSeek adapters, sample finalization. Live calls need Aaron's explicit say-so.

## Update — 6 November 2026 (later): DeepSeek first
Aaron decided to run only DeepSeek V4-Pro first (cheapest; also the model for repeat runs that measure noise).
The OpenAI pilot is paused, not abandoned; its hash (7c12cf84...) is stale because the shared ledger code
changed. DeepSeek adapter, launcher and tests are in place with the live gate off; see `DEEPSEEK_PILOT.md`.
