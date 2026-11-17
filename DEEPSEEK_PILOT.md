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
