# SPDX-License-Identifier: Apache-2.0
"""adopt: a draft from another generator becomes slots, or a named gap."""
from __future__ import annotations

from claimforge.adopt import ALLOWED, AMBIGUOUS, MATCHED, UNMATCHED, analyze, rewrite, summary
from claimforge.manifest import Entry

ENTRIES = {
    "auc.random": Entry(0.917, "e.csv:r"),
    "auc.blocked": Entry(0.877, "e.csv:b"),
    "capture.in": Entry(0.627, "h.csv:c"),
}


def test_a_matched_decimal_becomes_a_slot():
    draft = "AUC was 0.917."
    findings = analyze(draft, ENTRIES)
    assert [f.kind for f in findings] == [MATCHED]
    assert rewrite(draft, findings) == "AUC was {{auc.random:.3f}}."


def test_a_percentage_consumes_its_sign():
    draft = "Capture was 62.7%."
    findings = analyze(draft, ENTRIES)
    assert findings[0].form == "percent"
    assert rewrite(draft, findings) == "Capture was {{capture.in:.1%}}."


def test_a_doi_is_not_a_number():
    assert analyze("See doi:10.5281/zenodo.25074702.", ENTRIES) == []


def test_two_candidates_are_left_alone():
    entries = {"a": Entry(0.917, "x"), "b": Entry(0.917, "y")}
    draft = "AUC 0.917."
    findings = analyze(draft, entries)
    assert findings[0].kind == AMBIGUOUS
    assert rewrite(draft, findings) == draft


def test_an_unmatched_number_is_named():
    findings = analyze("AUC 0.913.", ENTRIES)
    assert findings[0].kind == UNMATCHED
    assert summary(findings)[UNMATCHED] == 1


def test_an_allow_listed_number_is_recognised():
    findings = analyze("Gap 0.040.", ENTRIES, {"0.040": "derived"})
    assert findings[0].kind == ALLOWED


def test_rewrite_is_position_stable_with_several_numbers():
    draft = "0.917 vs 0.877 and 62.7%."
    findings = analyze(draft, ENTRIES)
    assert rewrite(draft, findings) == "{{auc.random:.3f}} vs {{auc.blocked:.3f}} and {{capture.in:.1%}}."
