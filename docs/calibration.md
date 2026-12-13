# Calibration: every rule is pinned by cases

The rules were written first and the cases came after, which is the wrong order. This table makes
the dependency explicit: for each rule, which case would fail if the rule were removed, which case
would fail if the rule became too broad, and what the harness still cannot see.

Add a case to `eval/cases.json` before changing a rule. A rule without a case is an opinion.

| rule | fires on (positive) | must not fire (negative) | precision boundary | without the rule |
|---|---|---|---|---|
| `unexplained_number` | `edited_decimal`, `percent_typo`, `impossible_percentage`, `stale_blocked_value`, `two_unexplained_numbers` | `base_passes`, `doi_section_table_ignored` | `four_decimal_precision`, `rounded_to_three_decimals` | a typed decimal ships |
| `unpaired_random_score` | `random_score_alone` | `plural_blocks_counts_as_blocked`, `base_passes` | — | an ambiguous split passes as "the AUC" |
| `gap_without_block_size` | `gap_without_block_size` | `allowlisted_derivation` | — | a magnitude claim with no scale |
| `locatability_without_grid` | `locatability_without_grid` | `locatability_with_grid` | — | an index quoted across incomparable grids |
| `symmetric_interval` | `symmetric_interval`, `two_warnings_at_once` | `explicit_interval`, `temperature_tolerance_not_a_score` | — | an asymmetric interval read as `±` |
| `MissingSlots` | `missing_slot` | every other case | — | a slot silently renders as `{{name}}` |

## What the calibration changed

Two rules were too broad and one was too narrow, each found by a case rather than by reading:

1. `gap_without_block_size` did not accept `1-degree` (hyphen). It rejected a paper that gave the
   block size. Fixed in the size pattern.
2. `unpaired_random_score` treated `blocks` as absent because it only matched `block` and `blocked`.
   It rejected a paper that reported both protocols. Fixed in the blocked pattern.
3. `symmetric_interval` fired on any `±`, including a measurement tolerance. It warned on a paper
   with no interval claim. Now it fires only when a score word is within 60 characters.

## Known misses

Recorded as expected outcomes, not failures:

| case | why it passes | risk |
|---|---|---|
| `integer_edit_passes` | integers are not audited | a count can be typed |
| `year_and_count_pass` | same | a year can be typed |
| `allowlist_can_hide_a_typo` | the allow-list is trusted | a wrong derivation can be excused by hand |

The allow-list miss is the sharpest: it is the one place where a human assertion overrides the gate,
and no automated audit can tell a careful derivation from a careless one. It is deliberately a
`known-miss` case so that the trade-off is visible in the scorecard rather than buried in a comment.

## Metrics

`python eval/run.py` reports three numbers, and all three matter:

- **detection** — reject cases caught with the expected rule. A gate that misses is decoration.
- **false rejects** — accept cases turned away. A gate that cries wolf gets switched off.
- **known misses** — recorded failures. A gate that only counts wins is a marketing document.
