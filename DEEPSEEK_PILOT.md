# DeepSeek V4-Pro pilot (prepared 6 November 2026; live calls still disabled)

Files: `deepseek_agent.py` (controller, ledger settings, gated transport), `launch_deepseek.py`
(hash-bound launcher), `test_deepseek_agent.py`, `test_launch_deepseek.py`. The ledger class in
`openai_agent.py` now takes per-provider rates and caps (OpenAI behaviour unchanged, tests pass).

## Checked on DeepSeek's official docs (api-docs.deepseek.com, read in Chrome, 6 Nov 2026)
- `POST https://api.deepseek.com/chat/completions`, model id `deepseek-v4-pro` (version DeepSeek-V4-Pro-0813).
- Per 1M tokens, peak: cache-miss input $1.32, cache-hit input $0.044, output $3.96. Off-peak is half.
  Peak = 01:00-04:00 and 06:00-10:00 UTC, Mon-Fri, excluding Chinese public holidays.
- Thinking mode is on by default (effort high). `reasoning_content` must be sent back on every later request
  that carries tools, or the API returns 400. `tool_choice` required/named is unsupported in thinking mode.
- Usage fields: `prompt_tokens` (= cache hit + cache miss) and `completion_tokens`; reasoning is part of completion.
- `max_tokens` 1 to 393,216 (we use 16,384, which includes reasoning). Usage is deducted from a prepaid balance.
- Conflicting third-party numbers ($0.435/$0.87) are older or promotional; the official table above is what we use.

## Design choices
- Accounting rates are the peak cache-miss and peak output prices: an upper bound, so real bills should be lower.
- No token-count endpoint is known, so each request is reserved at its byte size (a token is at least one byte)
  plus 2,048 tokens of headroom; requests over 600,000 bytes stop the run (`context_limit`).
- Caps: $4 per task, $8 for the two-task campaign, 30 turns, 1,800 s per task, 300 s per request,
  120 s per shell command, no retries, one attempt per task.
- Several tool calls in one response are validated first, then run in order; any bad call stops the run before anything executes.

## Not verified until the first live call
- The exact `model` string returned (the check accepts any name containing `v4-pro`, case-insensitive).
- Whether a 300 s request deadline suits slow thinking responses; how often the model emits several tool calls.
- That 120 s per command is enough for the full Credo suite (unmeasured).
- The ledger is not an account-wide cap (deleting its file resets it). The real backstop is the prepaid
  balance: top up only what the pilot needs.

## Steps for Aaron
1. Create a DeepSeek platform account and API key; top up a small prepaid balance (about $10 for the pilot). Payments are yours to make.
2. In the terminal that will run the pilot: `read -s DEEPSEEK_API_KEY && export DEEPSEEK_API_KEY`.
3. Say "go". Claude flips `DeepSeekTransport.LIVE_ENABLED`, commits, and prints `python launch_deepseek.py show`; paste the hash back as approval.
4. Run once per task with `--task`, `--confirm-campaign-sha256` and a fresh `--output`. Read every trajectory before counting a failure.

## Cache and cost reporting (added 6 Nov 2026)
Each settled request appends cache-hit tokens, cache-miss tokens, output tokens and reasoning tokens to
`usage.jsonl` in the run's output folder. After a run (or a stop) the launcher writes `usage-summary.json` and prints
the cache-hit rate and an estimated cost at official prices (peak, and off-peak at half). Missing or inconsistent
cache fields are counted as misses and flagged. The enforced ledger ceiling still charges every input token at the
full miss price, so the estimate is for planning the $200 budget, not for safety.

## Live gate opened — 16 November 2026
`DeepSeekTransport.LIVE_ENABLED` is now True, so real API calls are possible. The remaining guards are both
Aaron's: `DEEPSEEK_API_KEY` must be exported in the launching shell, and the exact campaign hash must be passed
to `run --confirm-campaign-sha256`. The hash is checked before the gate and before the key, so a stale or
unreviewed hash still refuses with exit code 2. Gate tests now patch the constant instead of asserting it is
False, and two new launcher tests cover "enabled but no key" (exit 4) and "key present but wrong hash" (exit 2).
The OpenAI pilot gate stays False.

## First live run and the four fixes it forced — 17 November 2026
First real run, `commanded__commanded-171` (kept at
`validation_runs/deepseek-commanded-171-402-no-balance/` for the earlier 402, and the 30-turn attempt):
`turn_limit`, not resolved, 30 provider requests, no edits at all. The agent explored sensibly (read the
process manager, router, dispatcher and the consistency test; ran the full suite at turn 23: 201 tests,
15 failures, 15.8 s) and was still reading `router.ex` when the turns ran out.
Measured, not assumed:
- Real cost 7-13 cents for 30 turns; the ledger's old figure of $1.24 was ~10x high because it charged
  every input token at the cache-miss price.
- Cache hit rate 94.9% (867,328 of 913,870 prompt tokens). Caching, not frugality, is what makes this cheap.
- `completion_tokens` does include reasoning tokens (turn 7: 490 output of which 431 reasoning), confirming
  the accounting assumption.
- 120 s per command is ample for Commanded's suite. Credo is still unmeasured.
Fixes, all of which change what every model sees and so had to land before any scoring run:
1. The prompt now carries a shared budget note (`harness_prompt.py`) and every command result reports
   `turns_remaining`. Before this, nothing told the agent it had 30 turns, so it had no reason to stop
   reading. That was a harness defect, not a model result; the 30-turn attempt is not evidence about DeepSeek.
2. `MAX_TURNS` 30 -> 80, `WALL_SECONDS` 1800 -> 3600, `MAX_BODY_BYTES` 600,000 -> 1,200,000 (~300K tokens).
   The per-request reservation stays worst case, which keeps a single runaway request under about $1.65.
3. `Ledger.settle` now bills a reported cache split at the cache rate (`cached_input_rate`), so the per-task
   cap applies to something close to the real bill. An unreported or inconsistent split is still billed
   entirely at the uncached rate. Reservations are unchanged: worst case, before each request.
4. `agent_runner.run` grades the end state whatever stopped the run (turn limit, wall clock, provider
   failure), via a `finalize()` step, and records `graded_end_state`, `changed_paths` and a patch. The
   30-turn attempt produced no diff at all, so "did it change anything" was unanswerable. Protected-path
   changes are still never graded.
Expect roughly $0.40-$1.00 per task at 80 turns, so about $1-2 for the two-task pilot.

## Pilot result: commanded__commanded-171, DeepSeek V4-Pro — 29 November 2026
`validation_runs/deepseek-commanded-171-a/`. Status `completed` (the agent stopped on its own at 59 of 80
turns), `grade_status: tests_failed`, `resolved: false`. 3,625,603 prompt tokens at a 97.97% cache hit rate,
36,692 output tokens; estimated $0.3986 peak / $0.1993 off-peak. The ledger's figure now equals the peak
estimate, which is the cache-split fix working as intended.

Verdict: a genuine model failure, not a harness or grader artifact.
- Exactly one test failed, the task's target test (`Commanded.Commands.DispatchConsistencyTest`, "process
  manager consistency should successfully dispatch command"). `missing` and `unexpected` were both empty, so
  the expected set ran and nothing else broke. The reference fix passes this same grading (the
  `-reference` cases in `check_agent_runner.py`), so the grader accepts a correct fix and rejects this one.
- The real fix is in `ProcessRouter`: `pending_acks` becomes a map keyed by `event_number` so acks for
  concurrent events are tracked separately. The agent instead theorised that a process-manager instance was
  waiting on its own router's subscription, and plumbed a new `:exclude` dispatch option through
  `router.ex` -> `dispatcher.ex` -> `consistency_guarantee.ex` -> `process_manager_instance.ex`. Coherent,
  well-written, wrong mechanism. Four files, all under `lib/`, no protected-path changes.
- Harness hygiene held up. The agent wrote its own `strongly_consistent_process_manager.ex` and a
  reproduction test (turns 26-35), then deleted both at turn 38, so the collected diff is lib/-only and
  `protected_changes` is empty. Nothing leaked into the graded patch.
- The target test and its `StronglyConsistentProcessManager` helper are added by the hidden test patch, so
  the agent could not run the failing test at all: the checkout has 201 tests, grading tracks 202. It
  reconstructed the helper from the prompt's `interface` section, made its own version pass, and reported
  "27 tests, 0 failures" for the suite it could see. That claim was accurate about what it ran and says
  nothing about task success. Self-verification is structurally unreliable in hidden-test evaluation; every
  write-up should say so rather than treating an agent's own test output as evidence.

Harness gap to fix before scoring runs: the checkout has no git identity, so `git stash` failed at turns
59-60 when the agent tried to A/B its change ("Please tell me who you are"). Set `user.name`/`user.email`
in the checkout during setup. Normal git workflows should work; this affects all models equally.
Pre-existing noise, not caused by the agent: a full default `mix test` shows 15 `Commanded.SubscriptionsTest`
failures that pass in isolation. Grading runs `--max-cases 1 --seed 42` and reported no unexpected
failures, so it is unaffected, but the full-suite flakiness should not be quoted as a baseline.

## Pilot result: rrrene__credo-1095 (control) — 29 November 2026
63 turns, $0.3385 peak / $0.1692 off-peak, 98.55% cache hit rate. The run was first discarded as
`protected_changes` because Credo's own test suite writes `test/fixtures/example_plugin_integration/
credo-debug-log.html`; the agent never referenced debug output. Re-grading the collected lib/-only patch
(`validation_runs/deepseek-credo-1095-a-regrade/`) gives `status: passed`, `resolved: true`, exit code 0,
1,492 tests tracked, nothing failed, missing or unexpected.

This closes the last open grader question from `EVAL_PRINCIPLES.md`: the tests accept a correct fix that is
not the reference patch. Both solutions group alias directives per module instead of per file, but the
reference threads a `{map, current_module}` accumulator through `Credo.Code.prewalk` and merges per-module
stats, while the agent replaced `prewalk` with its own recursive traversal and put the module scope in the
grouping key. Different code, same behaviour, accepted. Together with the Commanded run, where a plausible
wrong fix was rejected, the grader is now tested in both directions.

Pilot summary: DeepSeek V4-Pro failed the OTP task and solved the non-OTP control, one attempt each. That is
the direction the project hypothesises and it carries no statistical weight: n = 1 pair, and both runs
executed under a harness that changed twice during the pilot. They are diagnostics, not scores.
Measured: ~$0.35 per task at peak rates, half that off-peak, so a 60-task pass costs roughly $20 on DeepSeek.
120 s per shell command is enough for both suites (slowest observed command: Credo 18 s, Commanded 16 s).

## Repeat attempts (added 29 November 2026)
`Ledger.begin(task, attempt)` now numbers attempts, with `PRIMARY KEY(task, attempt)`: the same attempt can
never be started twice, so an interrupted run is never silently repeated under its own name, but a
deliberate repeat is allowed. `launch_deepseek.py run` and `launch_pilot.py run` require `--attempt`. A
ledger written before this change is rejected with `ledger_schema_outdated` rather than migrated.
`run_attempts.sh <hash> [n]` runs every task for attempts 1..n in sequence, skips outputs that already
exist, and stops at the first failing run.
