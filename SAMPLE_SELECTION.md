# Sample selection rule — ADOPTED 2 December 2026 (same-repo matching)

This is the claim the project rests on. It is frozen as of this commit and must not be revised
while looking at pass rates. Aaron chose same-repo matching on 2 December 2026, accepting a
smaller sample in exchange for controlling the library-type confound.

**The claim this sample can support:** within a repository, do coding agents resolve fixes that
touch process and OTP code less often than fixes that do not?

## Feasibility, measured first
Measured against the pinned `nebius/SWE-rebench-V2` snapshot (`train.parquet`, 32,079 rows):
- **416 Elixir tasks across 61 repositories.**
- **34 strong-OTP candidates**: two or more distinct OTP signals among the reference patch's
  added lines (signal list below). 25 more have exactly one signal and would need review by hand.
- **354 tasks with no OTP signal and at least one `lib/` change** — controls are abundant.
- **Same-repo pairing ceiling: 29 pairs**, before any validation, concentrated as:
  commanded 7, phoenix 6, cachex 4, grpc 2, mimic 2, and nine projects with 1 each.
- **Concentration:** the top four projects supply 23 of the 34 OTP tasks.

**So the planned 30 OTP + 30 control sample does not exist.** The honest ceiling is 29 same-repo
pairs before validation attrition (image builds, reference fix must pass, untouched baseline must
fail, content audit), so expect roughly 18-22 usable pairs.

`poolex` shows the central confound in miniature: 6 OTP tasks and 1 non-OTP task, because poolex
*is* a worker pool — nearly everything in it is process code. Meanwhile the control-rich projects
are parsers and formatters (credo, elixir-styler, absinthe, ecto). Comparing OTP tasks to non-OTP
tasks *across* projects therefore compares concurrency-infrastructure libraries against
parsing libraries, and that comparison cannot distinguish "OTP is hard" from "those libraries are
different". Same-repo pairing is the only control for it, and it is what caps the sample at ~20.

## Construct: what counts as an OTP task
Classified from the **reference patch**, which is ground truth for what the fix requires and is
never visible to the agent. Classification is frozen before any run.

A task is **OTP** when the reference patch's added or removed lines in `lib/` do at least two of:
- define or change an OTP behaviour callback (`handle_call`, `handle_cast`, `handle_info`,
  `handle_continue`, `init`, `terminate`, `code_change`) or a `use GenServer/Supervisor/
  DynamicSupervisor/GenStage` / `@behaviour` declaration;
- change supervision structure (`child_spec`, restart strategy, `Supervisor.`, `DynamicSupervisor.`);
- change process lifecycle or messaging (`spawn`, `Process.monitor/link/exit/send_after`, `send`,
  `receive`, `GenServer.call/cast/reply`, `Task.async/await`);
- change cross-process state or naming (`:ets`, `Registry`, `Agent`, `:persistent_term`).

A task is a **control** when none of those appear in the patch's changed lines and the fix is
sequential: data transformation, parsing, formatting, string or AST work, config handling.

Tasks matching exactly one signal, or mixing substantial OTP and sequential work, are **excluded**
rather than assigned. Every classification records which lines triggered which criterion, so the
label can be re-derived by someone else from the committed evidence.

## Matching rule
1. **Same repository.** A pair is one OTP task and one control from the same project.
2. **At most 4 pairs per project**, so no single library dominates. This trims the 29-pair ceiling
   to about 24 before validation.
3. Within a project, choose the control whose reference patch is closest to the OTP task's on
   changed `lib/` files (within +/-1 where possible) and added lines (within 2x).
4. Pairs are formed and committed before any model runs. No pair is swapped after seeing results;
   a task that fails validation removes the whole pair.

## Exclusions (applied before pairing)
Reference fix does not pass, untouched baseline does not fail, image will not build, the content
audit finds the fix or hidden tests in the image, the task has no `lib/` change, or the hidden
tests are not deterministic across two baseline runs.

## Pre-registered analysis
- **Primary:** per model, the paired difference in outcome across matched pairs. With binary
  one-attempt outcomes that is McNemar's exact test on discordant pairs; with repeated attempts,
  a paired test on per-task pass fractions.
- **Honest power:** at ~20 pairs, only a very large difference is detectable. A 40-point gap
  (say 70% control vs 30% OTP) gives roughly 70% power; a 20-point gap is not detectable at all.
  The quantitative result is therefore *suggestive*, and must be reported as such.
- **Planned qualitative analysis, declared now so it is not a post-hoc discovery:** for every
  failed OTP task, categorise the root-cause theory the agent adopted, and record whether repeated
  attempts converge on the same wrong mechanism. The pilot already showed DeepSeek proposing the
  identical wrong `:exclude` design twice on `commanded-171` while never touching `pending_acks`.
  A consistent, characteristic wrong answer is a stronger and more interesting result than a
  pass-rate gap, and it does not depend on the sample size.
- **Repeated attempts beat extra models for precision.** Three attempts per task turn a binary
  outcome into a pass fraction. Within the $200 ceiling: 20 pairs = 40 tasks; 3 attempts on
  DeepSeek (~$42) plus 1 attempt each on Sol (~$32) and Sonnet (~$34) is about $108, leaving
  room for re-runs of provider-interrupted runs.

## Realized sample (built 2 December 2026, `build_pairs.py` -> `sample/candidate_pairs.json`)
Applying the rule to the 416 Elixir tasks: 34 OTP, 350 controls, 28 excluded for a single signal,
4 excluded for no `lib/` change. Matching within project at the adopted tolerance (files +/-1,
changed lines within 2x, max 4 pairs per project) yields **13 pairs across 9 projects**.

The tolerance was swept before adoption to check it was not doing the work:

| file tolerance | ratio <= 2 | ratio <= 2.5 | ratio <= 3 |
|---|---|---|---|
| +/-1 (adopted) | 13 | 14 | 14 |
| +/-2 | 14 | 15 | 15 |
| +/-1 or 25% | 14 | 15 | 15 |
| +/-1 or 50% | 15 | 17 | 17 |
| unbounded | 17 | 17 | 17 |

Loosening every constraint buys four pairs. The ceiling is set by how few OTP tasks sit in projects
that also contain size-comparable controls, not by the tolerance, so the strictest setting is kept:
it costs almost nothing in sample size and keeps match quality defensible. That this choice was made
from the sweep, before any model ran, is what makes it legitimate.

## Consequences for the analysis
13 pairs, less validation attrition, is about 9-13 usable pairs. A paired significance test on
binary one-attempt outcomes cannot work at that size: with 11 pairs, essentially every discordant
pair would have to fall the same way to clear p < 0.05. Therefore:
- **The headline result is qualitative**: the failure-mode analysis declared above, in particular
  whether repeated attempts converge on the same wrong mechanism on OTP tasks.
- **The quantitative result is descriptive**: per-task pass fractions over three attempts, reported
  with an interval, explicitly not a significance claim.
- **Three attempts per task per model**, which turns each task into a fraction rather than a coin
  flip, and is worth more here than a fourth model. 26 tasks x 3 attempts x 3 models is about $155
  at measured rates, inside the $200 ceiling.
