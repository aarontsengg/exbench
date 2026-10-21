# Repaired evaluation variants

These are separate from original upstream validation and the selected sample.
Each variant records exact adjustments, original and revised expectations, and
evidence. A successful variant is not automatically included in agent evaluation.

## Cachex historical integration — 20 October 2026

`whitfin__cachex-292--historical-integration-v1.json` and
`whitfin__cachex-294--historical-integration-v1.json` target the retained historical
images with unchanged upstream tests. #292 records observed baseline transitions;
#294 records only the required passing inventory because its baseline cannot
compile the explicitly requested warmer API. Neither category permits compilation
failure to pass grading. `prepare_cachex_integration.py` generates the definitions
from the recorded historical evidence. See `../GRADER.md` for usage.

## Current Commanded integration variants — 2026-10-18

The current grader configurations are #139 integration-v1, #171 integration-v3,
#290 integration-v2, #335 integration-v2, and #380 integration-v3. The sections
below preserve earlier findings; these newer variants address the specific
wording/fixture/parser problems recorded there. They do not amend upstream data
or select tasks for the final sample.

See `../GRADER.md` for usage and `../findings/grader/COMMANDED_REPAIRS.md` for
repair rationale. Verified local controls are recorded separately in
`../findings/grader/commanded-integration-summary.json`; manifest status remains
the preparation-time candidate status so recorded manifest hashes stay stable.
All failed intermediate runs remain in the findings. The one-off #171 deposit
timeout is still an unresolved reliability caveat.

## Phoenix HTML #282 compatibility v1

`phoenixframework__phoenix_html-282--compatibility-v1.json` records a verified
transition in the existing repaired runs: base has 149 passing parsed IDs and
one failing ID (`content_tag`); gold passes all 150.

The variant adds only the five individually investigated date/template tests to
PASS_TO_PASS. FAIL_TO_PASS remains `content_tag`. It does not infer expectations
automatically from arbitrary passing output or discard failures. The original
dataset and strict validation summary are unchanged.

The shared compatibility patch changes library code: a fixed year anchor and a
fallback template line number. These changes must be disclosed if this variant
is ever evaluated. This is a diagnostic artifact, not a production library fix.

Run `.harness-venv/bin/python evaluation_variants/record_phoenix_html_282.py`
from the project root to verify existing log hashes and exact outcomes, then
regenerate the manifest. This command does not rerun containers. The raw logs
and original task export must be available locally.

Before final inclusion, the agent harness must apply the variant consistently
and use its explicitly versioned expectations. Repeated-run reliability and
native amd64 validation remain untested.

## Commanded #171 historical fixtures v1

`commanded__commanded-171--historical-fixtures-v1.json` records the audited
historical-runtime variant. Both seeds (42 and 7) have 202 raw tests: base has
one process-manager consistency failure and gold has none. The historical
parser produces 199 unique names because some test names repeat across modules.

The failure expectation is the individually reviewed dispatch-consistency test.
The complete remaining observed passing inventory is retained for regression
checking, with 17 former upstream failing IDs now listed as regressions and
40 additional IDs. This inventory was not individually audited for fairness;
it is not authorization to score agents against it yet.

Run `.harness-venv/bin/python evaluation_variants/record_commanded_171.py` to
verify both raw-log hashes, reparse results, check patch/image identities and
regenerate the manifest. No containers or model calls are started by this step.

Before agent scoring: integrate the variant and replace name-only test identity
with module-qualified identity so duplicate names cannot mask outcomes. Final
sample selection remains unchanged.

## Commanded #139 — hold for specification mismatch

The repaired historical suite passes gold under both tested seeds, but final
inclusion is on hold. Two router-validation assertions demand literal error
messages absent from the supplied issue/interface. The interface mentions error
types and conditions, which does not specify their exact wording. The deprecated
callback assertion also matches a literal message; the handler fixture repair
fixes its causal isolation but does not resolve wording fairness.

Do not classify a wording-only failure as inability to fix the OTP issue. No
assertion has been deleted or relaxed, and no task has been removed from the
saved draft. A future separately versioned repair must either explicitly specify
the public error contract or justify assertions on documented behavior. This
requires a consistent policy, not silently changing expectations to favor a run.
See `findings/commanded-batch/139-inclusion-decision.json`.

## Commanded #171 v2: distinct test identities

`commanded__commanded-171--historical-fixtures-v2.json` supersedes v1's name-only
inventory. It identifies tests by both module and name: 201 PASS_TO_PASS and one
FAIL_TO_PASS, totaling all 202 raw tests. Both saved seeds reproduce that exact
inventory and status transition. The original v1 remains available as evidence.

Three names collided: the local and Phoenix pubsub broadcast tests, their tracker
tests, and the event-handler/process-manager `__name__/0` tests. #139 similarly
has two PubSub collisions; all 179 identities are recovered with seven base
failures. No additional failures appeared in the audited runs.

Run `findings/commanded-batch/test_qualified_historical.py` for parser checks,
then `findings/commanded-batch/check_qualified_results.py` with the harness Python
environment to verify all eight saved logs and regenerate qualified evidence/v2.
The new parser requires serial trace output and rejects missing summaries,
inconsistent counts, orphan completions, and repeated completed identities.
It is a diagnostic adapter, not yet integrated into the agent grader. Sample
membership and original upstream validation results remain unchanged.

## Remaining Commanded historical variants

#290 and #380 now have `--historical-reviewed-v1` manifests with qualified
identities and two-seed evidence. #290 uses an isolated PubSub test fixture and
has five failures before the fix / all 212 passing after. #380 needs no fixture
repair and has one failure before / all 360 passing after. These are diagnostic
variants pending grader integration and final eligibility review.

Run `.harness-venv/bin/python evaluation_variants/record_remaining_commanded.py`
to verify saved results and regenerate them. #335 remains on hold: its repaired
subscription-monitor fixture works, but a separate reset-from-current regression
failed in one order. See `findings/commanded-batch/REMAINING_THREE_AUDIT.md`.


Broadway #95 integration update (20 Oct 2026): a separately versioned readiness
repair is documented, but actual grader integration remains on hold. Empty
patches have 19 failures in both orders; reference seed 42 misses an
acknowledgement in the separate no-batcher shutdown test, while seed 7 passes
101 checks. No final selection or paid calls. See
`findings/broadway-repairs/REPORT.md` and `grader-results-v1.json`.

Broadway #95 integration-v2 now passes local empty/reference checks with the
versioned production handshake repair. V1 remains held and preserved. V2's
manifest is the immutable pre-check candidate specification; the separate
`findings/broadway-repairs/grader-results-v2.json` records successful integration.
Final sample selection remains false. See `findings/broadway-repairs/GRADER_V2.md`.

Credo #1095 `--nested-default-suite-v1` is locally integration-verified at seeds
42 and 7, with an explicit frozen default-suite nonexecuted inventory. Results
are in findings/credo-config/grader-results-1095-v1.json. No final selection.
