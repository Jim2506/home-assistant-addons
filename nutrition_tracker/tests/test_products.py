"""Pure product logic: EAN, Open Food Facts drafts and search, units, generic food drafts."""
import pytest
import requests

from app import llm, products


class Response:
    def __init__(self, data, status=200):
        self.data, self.status_code = data, status

    def json(self):
        return self.data

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code))


@pytest.mark.parametrize("code,ok", [("4006040000006", True), ("4006040000005", False), ("40084060", True),
                                     ("123", False), ("40060400000a6", False)])
def test_valid_ean(code, ok):
    assert products.valid_ean(code) is ok


def test_off_draft_converts_kj_and_takes_the_serving():
    d = products.off_draft("40084060", {"product_name": "Müsli", "brands": "Kölln, Peter Kölln", "product_quantity": "500",
                                        "serving_size": "40 g", "serving_quantity": 40,
                                        "nutriments": {"energy-kj_100g": 1548, "proteins_100g": "12,5"}})
    assert (d["name"], d["brand"], d["package_grams"], d["kcal"], d["protein"]) == ("Müsli", "Kölln", 500, 370, 12.5)
    assert d["portions"] == [{"name": "40 g", "grams": 40}]


def test_search_off_keeps_only_usable_products():
    seen = {}

    def get(url, params, headers, timeout):
        seen.update(params, ua=headers["User-Agent"])
        return Response({"products": [
            {"code": "40084060", "product_name": "Vollmilch", "nutriments": {"energy-kcal_100g": 64}},
            {"code": "40084060", "product_name": "Doppelt", "nutriments": {"energy-kcal_100g": 64}},
            {"code": "123", "product_name": "Kurz", "nutriments": {"energy-kcal_100g": 1}},
            {"code": "4006040000006", "product_name": "", "nutriments": {"energy-kcal_100g": 1}},
            {"code": "96385074", "product_name": "Ohne Werte", "nutriments": {}},
        ]})
    assert [d["name"] for d in products.search_off("milch", get=get)] == ["Vollmilch"]
    assert seen["search_terms"] == "milch" and "@" not in seen["ua"]


def test_search_off_reports_a_failure_in_german():
    def get(*a, **k):
        raise requests.ConnectionError("down")
    with pytest.raises(RuntimeError, match="nicht erreichbar"):
        products.search_off("milch", get=get)


@pytest.mark.parametrize("v, want", [
    (370.45, 370.5), (12.25, 12.3), (12.35, 12.4), (37.25, 37.3), (0.05, 0.1), (0.049999999999999996, 0), (0, 0), (370, 370),
    (370.44, 370.4), (-0.25, -0.2), (-0.35, -0.3), (-0.26, -0.3)])
def test_tenths_are_rounded_as_in_the_app(v, want):
    """BUG-150: halves up, also below 0, as Math.round(v * 10) / 10; round() takes the even digit or the binary value."""
    assert products.tenths(v) == want


def test_unit_grams_and_values():
    p = {"portions": [{"name": "Scheibe", "grams": 40}], "piece_grams": 55, "package_grams": None, "kcal": 250, "fat": None}
    assert [products.unit_grams(p, u, "Scheibe") for u in ("g", "ml", "portion", "piece", "package")] == [1, 1, 40, 55, None]
    assert products.unit_grams(p, "portion", "Laib") is None
    v = products.values_of(p, 80)
    assert v["kcal"] == 200 and v["fat"] is None


def test_food_draft_from_the_model():
    d = llm.food_draft({"known": True, "name": " Reis, gekocht ", "kcal": "130", "protein": 2.7, "carbs": 28, "fat": 0.3,
                        "piece_grams": None, "portions": [{"name": "Portion", "grams": 150}, {"name": "x", "grams": -1}, "y"]})
    assert d["name"] == "Reis, gekocht" and d["kcal"] == 130 and d["source"] == "estimate"
    assert d["portions"] == [{"name": "Portion", "grams": 150}]
    assert llm.food_draft({"known": False, "name": "Tisch"}) is None


@pytest.mark.parametrize("answer", [None, [], "Reis", {"known": "ja", "name": "Reis", "kcal": 130}, {"known": True, "name": None},
                                    {"known": True, "name": ["Reis"]}, {"known": True, "name": "  "}])
def test_an_odd_estimate_gives_no_draft(answer):
    assert llm.food_draft(answer) is None


def test_an_estimate_is_repaired():
    d = llm.food_draft({"known": True, "name": "x" * 1000, "kcal": "130,5", "protein": "viel", "fat": -1, "piece_grams": "abc",
                        "portions": {"name": "Portion"}, "extra": [1]})
    assert (d["name"], d["kcal"], d["protein"], d["fat"], d["piece_grams"], d["portions"]) == ("x" * 200, 130.5, None, None, None, [])
    d = llm.food_draft({"known": True, "name": "Reis", "kcal": 130,
                        "portions": [None, {"name": 5, "grams": 10}, {"name": "x" * 500, "grams": "150"}]})
    assert d["portions"] == [{"name": "x" * 200, "grams": 150}]
