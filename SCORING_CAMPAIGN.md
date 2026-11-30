# Scoring campaign plan (drafted 29 November 2026, after the DeepSeek pilot)

The pilot is finished. Its runs are diagnostics, not scores: they ran under a harness that
changed four times while they were happening. Nothing from `validation_runs/deepseek-*` goes
into a published number.

## What the pilot established
- The pipeline works end to end and a model-written patch can pass (`rrrene__credo-1095`, 4/4).
- The grader is tested in both directions: it accepts a correct fix that differs from the
  reference commit, and rejects a plausible wrong one.
- Outcomes on these two tasks do not flip across attempts. The variance was in the provider.
- DeepSeek reached the *same wrong theory* on Commanded in both full attempts (an `:exclude`
  dispatch option across four files) and never touched `pending_acks`, where the fix belongs.
  A consistent wrong answer is a much stronger finding than a coin-flip failure rate.
- Cost, measured: ~3M prompt tokens per run at 97-98% cache hit, ~35K output tokens.
  DeepSeek ~$0.35/run at peak, half off-peak.

## Decisions
1. **One frozen campaign.** Every task, model and attempt runs under a single campaign hash.
   Any harness change starts a new campaign and invalidates the runs before it.
2. **Attempts.** One attempt per task per model, plus three attempts on a subset for a noise
   estimate. The pilot's stability argues for one, but both pilot tasks sit far from the 50%
   line, which is exactly where flipping would happen, so the subset is not optional.
   Noise subset on DeepSeek only, to keep it affordable.
3. **Run validity.** `agent_runner.classify_run` marks a run scoreable when the agent reached
   its own stopping point or a budget we set (`completed`, `protected_changes`, `turn_limit`,
   `timeout`, `output_limit`), or when it resolved. Provider and transport failures
   (`request_deadline`, `provider_http_*`, `error`, ...) are not scoreable and are re-run under
   a new attempt number; both runs are kept. An interrupted run that resolved still counts as a
   pass, because a run cannot pass by accident.
   Three of six pilot runs were interrupted this way, so without this rule provider flakiness
   would land on whichever model happened to run during a bad window.
4. **Provenance in the result.** Every run records `campaign`, `campaign_sha256` and `attempt`.
   Scoring selects on those fields, never on folder names.
5. **Scheduling.** Avoid DeepSeek peak hours (01:00-04:00 and 06:00-10:00 UTC, Mon-Fri): on
   29 November the slow window overlapped peak start, two runs took 45 and 73 minutes for fewer
   requests than runs that took 7 and 15, and peak also doubles the price.

## Budget, at measured token volumes (~3M prompt at 98% cache hit, ~35K output per run)
| Model | Rates in/out/cached per MTok | Est. per run | 60 tasks |
|---|---|---|---|
| DeepSeek V4-Pro | $1.32 / $3.96 / $0.044 (peak; half off-peak) | $0.35 | ~$21 |
| GPT-6.1 Sol | $2.00 / $10.00 / $0.10 | ~$0.80 | ~$48 |
| Claude Sonnet 5.5 | $2.00 / $10.00 / $0.10 | ~$0.85 | ~$51 |
One attempt on 60 tasks across three models: roughly $120. Noise subset (8 pairs x 2 extra
attempts, DeepSeek only): ~$11. Re-runs of interrupted runs at the pilot's 1-in-3 rate: ~$40.
Total ~$170 against the $200 ceiling. Sonnet and Sol per-run figures are projections from
DeepSeek's token volumes and must be re-estimated after the first few real runs of each.

## Open work, in order
1. **Build and validate the 60-task sample** (30 OTP + 30 matched controls). For each: pin the
   image, build the variant, confirm the reference fix passes and the untouched baseline fails,
   and run the image content audit. This is the long pole; everything else is ready.
2. **Anthropic adapter** for Sonnet 5.5 (`$2 / $10 / $0.10` cached; cache writes $2.50 for 5m).
   The DeepSeek adapter is the template: same safeguards, same shared `harness_prompt`.
3. **Re-approve the OpenAI campaign.** Its hash is stale and its gate is still closed.
4. **Freeze and run**, cheapest model first, outside peak hours.

## Not decided yet
- How the 30 OTP tasks are chosen, and what makes a control "matched". This is the claim the
  whole project rests on and it needs writing down before any scoring run, not after.
- Whether to report pass-on-one-try only, or add all-attempts-pass on the noise subset.
