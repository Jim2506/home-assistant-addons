"""Unit tests for shopping-list aggregation rules (no HTTP)."""
import json

import pytest

from app.names import name_key
from app.shopping import aggregate, needs_more


def entry(wanted, recipe_servings, *ings):
    return {"ps": wanted, "rs": recipe_servings,
            "ingredients": json.dumps([{"name": n, "amount": a, "unit": u, "category": "Sonstiges"} for n, a, u in ings])}


def test_scales_to_wanted_servings():
    agg = aggregate([entry(4, 2, ("Zwiebel", 1, "Stk."))])
    assert agg[("zwiebel", "Stk.")]["amount"] == 2


def test_converts_kg_and_l_to_base_units_before_summing():
    agg = aggregate([entry(2, 2, ("Mehl", 0.5, "kg")), entry(2, 2, ("Mehl", 250, "g")), entry(2, 2, ("Milch", 1, "l"))])
    assert agg[("mehl", "g")]["amount"] == 750
    assert agg[("milch", "ml")]["amount"] == 1000


def test_merges_case_insensitively_and_keeps_first_spelling():
    agg = aggregate([entry(2, 2, ("Zwiebel ", 1, "Stk.")), entry(2, 2, ("zwiebel", 2, "Stk."))])
    assert list(agg) == [("zwiebel", "Stk.")]
    assert agg[("zwiebel", "Stk.")] == {"name": "Zwiebel", "amount": 3, "unit": "Stk.", "category": "Sonstiges", "note": None,
                                        "to_taste": False}


def test_one_key_for_names_with_sharp_s_and_in_the_excluded_list():
    """name_key everywhere (decision 0063): ß and ss are the same item, and the check dialog's
    exclusions match the list's keys."""
    agg = aggregate([entry(2, 2, ("Weißwein", 100, "ml")), entry(2, 2, ("WEISSWEIN", 200, "ml"))])
    assert list(agg) == [("weisswein", "ml")] and agg[("weisswein", "ml")]["amount"] == 300
    excluded = {**entry(2, 2, ("Weißwein", 100, "ml")), "excluded": json.dumps([name_key("Weisswein")])}
    assert aggregate([excluded]) == {}


def test_to_taste_in_the_same_unit_is_kept_next_to_the_amount():
    agg = aggregate([entry(2, 2, ("Petersilie", 1, "Bund")), entry(2, 2, ("Petersilie", None, "Bund"))])
    assert agg[("petersilie", "Bund")]["amount"] == 1
    assert agg[("petersilie", "Bund")]["to_taste"] is True
    only = aggregate([entry(2, 2, ("Pfeffer", None, None)), entry(2, 2, ("Pfeffer", None, None))])
    assert only[("pfeffer", None)]["to_taste"] is False  # plain "n.B." already says it


def test_different_units_stay_separate():
    agg = aggregate([entry(2, 2, ("Salz", 1, "TL")), entry(2, 2, ("Salz", None, None))])
    assert set(agg) == {("salz", "TL"), ("salz", None)}
    assert agg[("salz", None)]["amount"] is None
    assert not agg[("salz", "TL")]["to_taste"]  # the other unit is its own item ("1 TL + n.B." in the app)


def test_missing_category_falls_back():
    e = {"ps": 1, "rs": 1, "ingredients": json.dumps([{"name": "X", "amount": 1, "unit": "g"}])}
    assert aggregate([e])[("x", "g")]["category"] == "Sonstiges"


def test_missing_servings_count_as_factor_one():
    assert aggregate([entry(None, None, ("Ei", 2, "Stk."))])[("ei", "Stk.")]["amount"] == 2


@pytest.mark.parametrize("old,new,expected", [
    (2, 2, False),
    (2, 1, False),
    (2, 3, True),
    (None, 1, True),
    (2, None, False),
    (None, None, False),
])
def test_needs_more(old, new, expected):
    assert needs_more(old, new) is expected


def test_notes_are_collected_without_duplicates():
    def with_note(note):
        return {"ps": 2, "rs": 2, "ingredients": json.dumps([{"name": "Schmelzkäse", "amount": 100, "unit": "g", "note": note}])}
    agg = aggregate([with_note("light"), with_note("Light"), with_note(None), with_note("Bio")])
    assert agg[("schmelzkäse", "g")]["note"] == "light, Bio"
    assert aggregate([with_note("")])[("schmelzkäse", "g")]["note"] is None
