# Superseded sample

candidate_pairs_before_repository_aliases.json is retained for provenance only. It is invalid under the shared repository cap: the two Commanded names represent the same GitHub repository and contributed seven tasks. Use the root candidate_pairs.json instead.

candidate_pairs_before_28_pair_target.json is the 30-pair draft, retained for provenance. It contains
phoenixframework__phoenix-2974 (quarantined: its sole FAIL_TO_PASS test passes on base) and
phoenixframework__phoenix-2721 (reference fix touches no lib/ path, so unpassable under this harness).
The live sample removes those two pairs, giving 28. Re-solving the MILP over the reduced pool was tried
and rejected: it retained only 2 of 30 pairs, pulled in 19 tasks with no hand review, and dropped both
pilot tasks whose images and variants are already built. The optimiser has no stability objective.
