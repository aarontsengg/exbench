# ExBench model roster (draft — planning only, nothing here authorizes spending)

Written 5 November 2026. Prices and model ids come from third-party summaries and
news pages, not from the vendors' own pages (those could not be fetched). Re-verify every
number on the official pricing page and model list before any run. Benchmark scores
quoted by vendors or aggregators are not ExBench results.

## Working set (Aaron chose fewer models, 5 November 2026; DeepSeek confirmed as third, 6 November)

1. GPT-6.1 Sol — adapter and ledger already exist; first pilot model.
2. Claude Sonnet 5.5 — second closed vendor at the same price point.
3. DeepSeek V4-Pro — cheap open-weight model, chosen over Gemini 3.8 Flash (needs a chosen host).

Rough uncached estimate from the table below: about $470 for 60 tasks across the three,
about $160 for a first pass of 10 pairs (20 tasks). Real cost depends on the pilot.
The larger list below stays as the option pool; no spending is authorized by this file.

## Budget ceiling (Aaron, 6 November 2026): $200 total for now

Proposed split, to be fixed in a new hash-bound campaign before any run (the current
campaign allows only $10 and two tasks): pilot on GPT-6.1 Sol <= $10; then roughly
$70 for Sonnet 5.5, $70 for GPT-6.1 Sol and $25 for the third model on a first pass of
10 pairs (20 tasks each), keeping about $25 as contingency. Uncached estimates for that
pass are ~$72 + ~$72 + ~$14 (DeepSeek) or ~$27 (Gemini 3.8 Flash). Gemini 3.8 Flash is
not cheaper than DeepSeek V4-Pro at list price (about 2x on the reference run).

## Why a roster, and why not "run everything"

The research question is whether agents do worse on OTP tasks than on matched control
tasks. Adding models helps only if each model sees the same tasks, the same scaffold
and the same limits. Each model adds a new provider adapter to build and a new bill, and
with 30 pairs and one attempt per task, a single model's gap is noisy: only large gaps
will stand out per model. Pooling across several models gives the cleaner answer to the
OTP-vs-control question; per-model numbers are secondary.

## Candidate models

List price, USD per million tokens (input / output). "Cached" rates are lower and matter
for agent loops that resend history.

| Tier | Model (API id) | Provider | Price in / out | Notes |
|---|---|---|---|---|
| Core | Claude Opus 5.5 (`claude-opus-5-5`) | Anthropic | $4 / $20 | 1M context at standard price |
| Core | Claude Sonnet 5.5 (`claude-sonnet-5-5`) | Anthropic | $2 / $10 | cache reads $0.10 |
| Core | GPT-6.1 Sol (`gpt-6.1-sol`) | OpenAI | $2 / $10 | cached $0.10, cache write $2.50; whole request bills 2x/1.5x above 272K input |
| Core | Gemini 3.8 Flash (`gemini-3.8-flash`) | Google | $0.75 / $3.75 introductory through 2026-12-31, then $1.50 / $7.50 | prices conflict across sources (one lists $0.375 / $1.88); found no sign Gemini 3.5 Pro has launched; one analyst reports ~30% more output tokens per task than 3.7 Flash |
| Core | DeepSeek V4-Pro | DeepSeek (open weights, MIT) | ~$0.435 / $0.87 | cheapest strong open-weight option; reported ~80% on SWE-bench Verified (vendor-reported) |
| Optional | Claude Fable 5.1 | Anthropic | $10 / $50 | most expensive; strongest Claude tier available |
| Optional | GPT-6 Astra | OpenAI | not found | OpenAI's flagship per reviews; price unverified |
| Optional | Grok 4.7 (`grok-4.7`) | xAI | $2 / $6 | 500K context; rates double above 200K prompt tokens |
| Optional | GLM-5.2 | Zhipu / Z.ai (open weights, MIT) | ~$0.94–1.40 / $3.00–4.40 | top open-weight on SWE-bench Pro per roundups |
| Optional | Claude Haiku 5.5 (`claude-haiku-5-5`) | Anthropic | $0.10 / $0.50 | rates become $0.50 / $2.50 for prompts over 100K tokens; agent histories can cross that |
| Not available | Claude Mythos 5.1 | Anthropic | — | not publicly available |

Also seen in roundups, not researched: Kimi K2.6/K3, Qwen 3.6/3.7, MiniMax M3, GPT-6 Luna.

## Illustrative cost (an assumption, not a measurement)

Assume one run uses 1.5M input tokens in total (history is resent every turn) and 60K
output tokens, with no caching. Real token use is unknown until the two-task pilot
runs, so this only shows the spread between models.

| Model | One run | 60 tasks, one attempt |
|---|---|---|
| Fable 5.1 | ~$18.00 | ~$1,080 |
| Opus 5.5 | ~$7.20 | ~$430 |
| Sonnet 5.5 | ~$3.60 | ~$215 |
| GPT-6.1 Sol | ~$3.60 | ~$215 |
| Grok 4.7 | ~$3.40 | ~$200 |
| GLM-5.2 | ~$2 | ~$120 |
| Gemini 3.8 Flash | ~$1.35 | ~$81 |
| Haiku 5.5 | ~$0.90 (over-100K rates) | ~$54 |
| DeepSeek V4-Pro | ~$0.70 | ~$42 |

Caching usually cuts input cost substantially, so these are rough upper-middle figures.
The current pilot cap of $5 per task would stop an Opus- or Fable-class run early.

## What the harness needs per provider

Today only the OpenAI controller exists, and live calls are off. Each provider needs a
transport and controller adapter with the same loop and the same single shell tool, its
own request/response shape, usage fields, thinking/reasoning setting, and ledger rates.
Anthropic uses its own Messages API; xAI and some hosts of open-weight models expose
OpenAI-compatible endpoints, which should be cheaper to add. Open-weight models need a
chosen host (and then the host's price and reliability apply).

## Design decisions before a full evaluation

1. **Same limits for every model.** Equal turn, wall-clock and output budgets, so the
   comparison is about the model. Dollar caps are a safety backstop and must be set per
   model so an expensive model is not cut off sooner than a cheap one.
2. **Thinking settings.** Each vendor names these differently. Pick a comparable medium-
   to-high setting per model and record it; defaults have shifted between model
   versions (Gemini's default thinking level dropped in one migration).
3. **Token counts are not comparable** across vendors (different tokenizers); compare
   dollars and turns, not raw tokens.
4. **Sample first.** Only about 23 of the original 60 tasks were strictly valid and the
   final 30 pairs are not chosen. Running a large matrix on an unfinished sample wastes
   money. Pilot (2 tasks) -> measure real tokens and cost -> finalize sample -> run.
5. **Possible contamination.** These tasks come from public GitHub history; newer models
   may have seen them. Note it as a limitation.
6. **Independence.** The author of this roster is itself a Claude model from Anthropic,
   whose models are on the list. Keep the harness identical across vendors and let
   Aaron verify the setup.

## Suggested order

1. Two-task pilot on one model (GPT-6.1 Sol, already wired) to measure real cost and
   failure modes.
2. Build the shared adapter interface; add Claude and one OpenAI-compatible host.
3. Finalize the 30-pair sample and protocol.
4. Run the core five; add optional models only if budget remains.

## Eval-quality plan — 6 November 2026
See `EVAL_PRINCIPLES.md`. Budget effect: repeated attempts are run on the cheapest model
(DeepSeek) on the pilot tasks first; main-run attempts per task are decided after the
pilot's noise and difficulty results. Official pricing for gpt-6.1-sol ($2/$10 per M,
cache write $2.50) was checked on OpenAI's pricing page on 6 November 2026 (short-context
table only; long-context and API field details still unverified).

## Kimi (Moonshot) pricing check — 16 November 2026
Read from platform.kimi.ai/docs/pricing/chat in Chrome. Per 1M tokens, input / output / cached input:
- `kimi-k3.1-pro` $2.00 / $10.00 / $0.20 (cache writes $2.00 for 5m, $4.00 for 1h)
- `kimi-k3.1-pro-highspeed` $4.00 / $20.00 / $0.20
- `kimi-k3` $3.00 / $15.00 / $0.30 (cache writes $3.00 for 5m, $6.00 for 1h)
- `kimi-k2.7-code` $0.95 / $4.00 / $0.19 and `kimi-k2.6` $0.95 / $4.00 / $0.16 — but the K2 series is closed to
  newly registered users as of 31 October 2026 and is planned for retirement by the end of December 2026, so it is
  not an option for a new account.
All K3 models: 1,048,576-token context; caching is automatic on repeated prefixes with a 5m default TTL; batch
inference (k3 and k3.1-pro) is billed at 60% of standard but is not usable for an interactive agent loop.
Conclusion: no Kimi model available to a new account is cheaper than DeepSeek V4-Pro ($1.32/$3.96 peak,
$0.66/$1.98 off-peak). Kimi K3 is about 2.3x DeepSeek's input and 3.8x its output at peak rates, and roughly
4.5x / 7.6x against off-peak. DeepSeek stays the cheap model. Kimi would be a capability addition, not a saving;
its API is OpenAI-SDK compatible, so the DeepSeek chat-completions controller could be reused if we ever add it.
