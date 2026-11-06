# ExBench eval principles (adopted 6 November 2026)

Source: Anthropic, "Demystifying evals for AI agents"
(https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents). An eval gives an
AI an input and grades the output. Five traits of a great eval, plus "grade your graders".
Status below is an honest self-assessment, not a claim that everything is done.

| Trait | ExBench status | Action |
|---|---|---|
| 1. Real work (20-50 tasks from real failures) | Met. Real merged fixes in real Elixir repos from the pinned SWE-rebench-V2 data; issue text is the prompt; 30 pairs planned. | None. |
| 2. The production agent | Gap. Our harness is a minimal loop: one shell tool, 30 turns, 120 s per command, 16,384 output tokens. It measures models in a minimal harness, not products such as Claude Code or Codex. | State this limit in every write-up. Consider one product-harness comparison later. |
| 3. Graded on outcomes | Met. Hidden tests run in a fresh container on the final files; code grades, no model judge. | None. |
| 4. Every run counts | Gap. Plan is one attempt per model per task, which cannot separate "cannot do it" from "unlucky". | Repeat pilot tasks 3x with DeepSeek (cheapest) to measure noise. Report pass-on-one-try over all pairs, and all-attempts-pass on a subset where budget allows. Do not triple everything: $200 would cover only about a third of the pairs. |
| 5. Hard enough (frontier tasks pass 30-70%) | Unknown until the pilot. OTP-vs-control comparison needs tasks that sometimes pass and sometimes fail. | After the pilot, replace tasks that are trivial or impossible for every model before the main run. |
| Grade the graders | Mostly met: reference fix passes, unfixed baseline fails, image leak audit clean, six-case runner suite. Missing: evidence that the tests accept a valid fix that differs from the reference patch. | Read every failed pilot trajectory and ask: agent wrong, or test too narrow / harness bug? Record the verdict per failure. |

Run-time rules that follow from this:
- Never drop or silently retry an attempt; keep all of them.
- A failure is not counted as a model failure until its trajectory has been read.
- Report the harness, limits and attempts-per-task next to every number.
