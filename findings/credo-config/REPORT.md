# Credo #1095: directory-depth diagnostic

21 October 2026. Unchanged reference code/tests pass from a deeper checkout;
the original root-level checkout failed the ancestor-directory count assertion.

The pinned test invokes `ConfigFile.relevant_directories(".")` and expects more
than one config-directory candidate. The implementation enumerates ancestors,
excluding the filesystem root. At `/credo`, there is one eligible ancestor;
at `/workspace/project/credo`, there are three. The previous failure is
consistent with this implicit directory-depth assumption.

Ran the original immutable image with the repository moved inside a fresh
container, preserving the base commit and source/test patches. No assertion,
production code or timeout changed. Network disabled; linux/amd64;
ERL_FLAGS=+JMsingle true; seed 42.

- Base: exit 2, two failures in MultiAliasImportRequireUse checks relevant to
  the task's multi-module alias issue.
- Reference: exit 0, zero failures.
- Both raw summaries: 21 doctests, 1471 tests, 66 excluded, 1 skipped.

This is a promising environment repair, not final strict validation. Complete
qualified inventory/skip accounting and comparison to upstream expectations
remain necessary. Do not call all listed checks executed or promote the sample.

`check.py` reproduces the pair with a fresh output directory. Image identity,
source-patch hashes and log hashes are in `results-1095.json`; raw logs under
`validation_runs/credo-nested-1095/`. Source snapshots are pinned to base commit
`a3c060855024c0e7b6301ce8d1f1411122c5e667`. No paid calls.

## Full inventory review

Parsed the existing seed-42 logs without rerunning or changing tests. A separate
strict parser retains module, kind (test/doctest), exact test name, and status.
It handles the literal carriage return in one test name without treating it as
a progress redraw. Four parser tests cover exclusions/skips/doctests, duplicate
names across modules, missing completions and duplicate completions.

| Status | Base | Reference |
| --- | ---: | ---: |
| Passed | 1,423 | 1,425 |
| Failed | 2 | 0 |
| Excluded | 66 | 66 |
| Skipped | 1 | 1 |
| Total identities (includes 21 doctests) | 1,492 | 1,492 |

Identities and the non-executed set match exactly between phases. Only the two
upstream FAIL_TO_PASS tests change status; both map uniquely to
Credo.Check.Consistency.MultiAliasImportRequireUseTest and pass on reference.
No passing test regresses.

All 1,019 upstream PASS_TO_PASS names map after explicitly extracting status
suffixes such as `(excluded)` and stripping outer whitespace for matching only.
Exact raw names are retained. 109 upstream names map to multiple qualified
identities. Of the 1,019 entries, 910 map only to passing checks, 104 only to
excluded checks, and 5 to a mixture of passed and excluded checks. This makes
a name-only upstream match insufficient evidence that all those checks ran.
The skipped check is Credo.Check.Design.SkipTestWithoutCommentTest / it should
report a violation. We have not established why every excluded check was tagged;
no exclusions were added by this diagnostic.

**Conclusion:** the intended two transitions are verified in this seed-42
nested-checkout run and every executed reference check passed. This is not a
claim that the entire available suite ran. Keep an explicit 67-check
non-executed inventory and require a deliberate exclusion policy before grader
integration/final eligibility. No automatic promotion or expectation rewrite.

`inventory.py` regenerates `inventory-1095.json`, including all identities,
transitions, upstream mappings and source-log hashes. No new model or Docker
runs were required for this review.

## Exclusion-policy review

All 67 nonexecuted checks are accounted for in pinned source:

- **49 slow integration checks:** module-level `slow: :integration` tags.
  `mix.exs` aliases `mix test` to `test --exclude slow --include slow:disk_io`.
  Disk-I/O checks are re-enabled; integration checks remain excluded.
- **17 unimplemented checks:** explicit `:to_be_implemented` module/test tags.
  `test/test_helper.exs` configures their exclusion. Its version-based exclusions
  do not apply on the observed Elixir 1.16.3 runtime.
- **1 explicit skip:** `SkipTestWithoutCommentTest / it should report a violation`
  has a real `@tag :skip` immediately before the test. Other skip strings inside
  that file are input fixtures, not suite configuration. The source gives no
  adjacent reason for skipping this test; do not invent one.

The default command already used these policies before our directory-depth
repair. No checks were newly disabled to obtain a passing reference.

**Decision:** retain the upstream default selection for a separately named
candidate evaluation variant. Preserve all 67 exact identities/statuses and
report their reasons/limits. Require every one of the 1,425 executed identities
to pass. Reject any newly missing, skipped, excluded or unexpected identity.
The current generic grader treats every non-PASSED row as a failure; it cannot
consume this inventory as-is. Integration needs explicit expected-nonexecuted
handling, not an adapter that silently calls them passed or drops them.

This is approval of a transparent default-suite scope, not validation of the
excluded functionality or final sample eligibility. Broadening coverage would
be a separate experiment. Full source/tag mapping and hashes are in
`exclusion-review-1095.json`; exact runner, test-helper and skipped-test sources
are retained in the adjacent `1095-*` files. No tests rerun or paid calls made
for this exclusion review.

## Grader integrated

The nested-default-suite-v1 variant passed empty/reference controls at seeds
42 and 7: empty patches have exactly two failures, references pass all 1,425
executed checks, and all 67 nonexecuted statuses remain exact. The shared grader
now explicitly verifies those statuses and retains them separately from passes.
Seven grader and four parser tests pass. See GRADER.md and
grader-results-1095-v1.json. Final sample eligibility remains separate.
