# Mechanical cross-check of the selected sample (2 December 2026)

**This is not the selection rule.** The sample was already chosen: `candidate_pairs.json` holds 30
pairs picked by MILP with seed 42, matched on (difficulty, patch_size_bucket), capped at 5 tasks per
repository, with verified repository aliasing, documented amendments, a quarantine list, and all 60
tasks reviewed by hand. Claude rebuilt a selection from scratch on 2 December without checking for
that file first, and briefly recorded a conflicting "same-repo matching, 13 pairs" rule. That was an
error; this file is what survives of it, as an independent check on the existing tags.

## Method
`build_pairs.py` classifies a task purely from the reference patch: a task is mechanically OTP when
at least two of four criteria groups appear in the changed lines of its `lib/` files (behaviour
callbacks, supervision structure, process lifecycle and messaging, cross-process state). This is a
deliberately crude syntactic test. It does not know whether a bug *required* OTP reasoning, only
whether the fix *contains* OTP constructs, so disagreement with a careful hand tag is expected.

## Result on the 60 selected tasks
| hand tag | mechanically OTP (>=2 groups) | single signal | no signal | no `lib/` change |
|---|---|---|---|---|
| otp (30) | 13 | 9 | 7 | 1 |
| control (30) | 0 | 0 | 30 | 0 |

**All 30 controls agree.** No control task contains an OTP construct in its fix, which is the
direction that matters most: the control group is clean.

## Two findings worth acting on
1. **`phoenixframework__phoenix-2721` changes no file under `lib/`.** Its fix lives in
   `installer/lib/...` and `installer/templates/...`. The harness collects only `lib/` changes
   (`make_patch` filters on that prefix), so an agent cannot pass this task no matter what it does.
   This needs an exclusion or a harness exception before any scoring run.
2. **Seven OTP-tagged tasks contain no OTP construct in the reference fix**
   (`commanded-380`, `kino-231`, `elixir_agent-37`, `elixir_agent-84`, `broadway-31`,
   `broadway-95`, `quantum-core-454`). This is not automatically wrong: a concurrency bug can be
   fixed by a one-line change in sequential code, and the tag may rest on the nature of the bug
   rather than the syntax of the patch. But the OTP/control contrast is the entire claim, so each
   of these should carry a written justification in the sample record, so a reader can see why it
   is an OTP task when its fix shows none.

## Still open from the real plan
`candidate_pairs.json` reports `runtime_validated: false` and `status: draft blocked` because it
still contains the quarantined `phoenixframework__phoenix-2974`. The remaining work is resolving
that quarantine through the existing amendment process, then runtime-validating all 60 tasks
(untouched baseline fails, reference fix passes) via `prepare_validation.py` and
`validate_reference.py`.
