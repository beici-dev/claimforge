# SPDX-License-Identifier: AGPL-3.0-or-later
"""Binding: a number must be rendered by a slot, not merely equal a stored value."""
from __future__ import annotations

from claimforge.audit import audit_binding
from claimforge.manifest import Entry
from claimforge.slots import render

ENTRIES = {"auc": Entry(0.917, "e.csv:auc")}


def test_a_slot_rendered_number_is_bound():
    text, used = render("AUC {{auc:.3f}}.", ENTRIES)
    issues, checked = audit_binding(text, [(u.start, u.end) for u in used])
    assert issues == []
    assert checked == 1


def test_a_literal_that_matches_the_value_is_unbound():
    text, used = render("AUC {{auc:.3f}}, and again 0.917 in prose.", ENTRIES)
    issues, _ = audit_binding(text, [(u.start, u.end) for u in used])
    assert [i.rule for i in issues] == ["unbound_number"]


def test_an_allowlisted_derivation_is_exempt():
    text, _used = render("The gap is 0.040.", ENTRIES)
    issues, _ = audit_binding(text, [], {"0.040": "derived"})
    assert issues == []
