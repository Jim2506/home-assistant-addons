"""Products, scanning and nutrition calculated from ingredients (decision 0034)."""
import base64
import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from app import config, db, importer, nutrition, off, product_data, products, state
from app.recipes import parse_recipe
from app.routes import products as product_routes

ORIGINAL_ESTIMATE_INGREDIENTS = importer.estimate_ingredients
ORIGINAL_READ_PRODUCT = importer.read_product
ORIGINAL_READ_BARCODE = importer.read_barcode
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100
JPEG_B64 = base64.b64encode(JPEG).decode()
EAN = "4006040000006"  # valid check digit


class FakeResponse:
    def __init__(self, status=200, data=None, content=b""):
        self.status_code, self.data, self.content = status, data, content

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def iter_content(self, size):
        return (self.content[i:i + size] for i in range(0, len(self.content), size))

    def raise_for_status(self):
        if self.status_code >= 400:
            raise products.requests.HTTPError(f"{self.status_code}")

    def json(self):
        return self.data


OFF_PRODUCT = {
    "product_name": "Cream cheese light", "product_name_de": "Frischkäse leicht", "brands": "Exquisa, Müller",
    "quantity": "200 g", "product_quantity": "200", "product_quantity_unit": "g",
    "serving_size": "30 g", "serving_quantity": 30, "image_front_url": "https://images.openfoodfacts.org/x.jpg",
    "nutriments": {"energy-kcal_100g": 137, "proteins_100g": 10.5, "carbohydrates_100g": "4,1", "fat_100g": 8.4,
                   "saturated-fat_100g": 5.6, "sugars_100g": 4, "salt_100g": 0.85},
}


def fake_estimates(items):
    return {i["name"].casefold(): {"name": i["name"], "kcal": 100, "protein": 10, "carbs": 10, "fat": 10,
                                   "unit_grams": {u: 50 for u in i["units"]}} for i in items}


def product_body(**extra):
    return {"name": "Frischkäse light", "brand": "Exquisa", "kcal": 100, "protein": 10, "carbs": 4, "fat": 5,
            "package_grams": 200, **extra}


def recipe_body(*ings, facts=None, servings=2):
    return {"title": "Nudeln", "servings": servings, "steps": ["Kochen"], "facts": facts, "seasons": [],
            "ingredients": [{"name": n, "amount": a, "unit": u, "category": "Sonstiges"} for n, a, u in ings]}


# --- Pure logic ---------------------------------------------------------------------------------

@pytest.mark.parametrize("code,ok", [
    ("4006040000006", True), ("4006040000005", False), ("96385074", True), ("036000291452", True),
    ("400604000000", False), ("40060400000a5", False), ("", False), (None, False),
])
def test_valid_ean(code, ok):
    assert products.valid_ean(code) is ok


def test_off_draft_maps_open_food_facts():
    d = products.off_draft(EAN, OFF_PRODUCT)
    assert (d["name"], d["brand"], d["quantity"], d["package_grams"]) == ("Frischkäse leicht", "Exquisa", "200 g", 200)
    assert (d["kcal"], d["protein"], d["carbs"], d["fat"], d["fiber"]) == (137, 10.5, 4.1, 8.4, None)
    assert d["portions"] == [{"name": "30 g", "grams": 30}]
    assert d["source"] == "openfoodfacts"


def test_off_draft_converts_kilojoules():
    d = products.off_draft(EAN, {"product_name": "X", "nutriments": {"energy-kj_100g": 418.4}})
    assert d["kcal"] == 100


def test_lookup_off_found_missing_and_unreachable():
    assert products.lookup_off(EAN, get=lambda *a, **k: FakeResponse(data={"status": 1, "product": OFF_PRODUCT}))["name"] == "Frischkäse leicht"
    off.forget()  # answers are kept for a while (review NT-9); each case below asks anew
    assert products.lookup_off(EAN, get=lambda *a, **k: FakeResponse(404)) is None
    off.forget()
    assert products.lookup_off(EAN, get=lambda *a, **k: FakeResponse(data={"status": 0})) is None
    off.forget()

    def down(*a, **k):
        raise products.requests.ConnectionError("timeout")
    with pytest.raises(RuntimeError, match="Open Food Facts nicht erreichbar"):
        products.lookup_off(EAN, get=down)


def test_lookup_off_sends_no_personal_user_agent():
    seen = {}

    def get(url, **k):
        seen.update(k["headers"])
        return FakeResponse(data={"status": 0})
    products.lookup_off(EAN, get=get)
    assert seen["User-Agent"] == products.USER_AGENT


@pytest.mark.parametrize("ing,product,estimate,grams", [
    ({"name": "Mehl", "amount": 200, "unit": "g"}, None, None, 200),
    ({"name": "Milch", "amount": 0.5, "unit": "l"}, None, None, 500),
    ({"name": "Mehl", "amount": 3, "unit": "EL"}, None, None, 30),
    ({"name": "Öl", "amount": 3, "unit": "TL"}, None, None, 15),
    ({"name": "Ei", "amount": 2, "unit": None}, None, {"unit_grams": {"Stk.": 60}}, 120),
    ({"name": "Ei", "amount": 2, "unit": "Stk."}, {"piece_grams": 55}, {"unit_grams": {"Stk.": 60}}, 110),
    ({"name": "Frischkäse", "amount": 1, "unit": "Packung"}, {"package_grams": 175}, None, 175),
    ({"name": "Tomaten", "amount": 1, "unit": "Dose"}, None, None, None),
    ({"name": "Salz", "amount": None, "unit": None}, None, None, None),
])
def test_ingredient_grams(ing, product, estimate, grams):
    assert products.ingredient_grams(ing, product, estimate) == grams


def test_recipe_nutrition_prefers_the_product():
    recipe = {"servings": 2, "ingredients": [
        {"name": "Frischkäse", "amount": 200, "unit": "g"}, {"name": "Nudeln", "amount": 100, "unit": "g"},
        {"name": "Salz", "amount": None, "unit": None}, {"name": "Safran", "amount": 1, "unit": "Prise"}]}
    prods = {"frischkäse": {"kcal": 100, "protein": 10, "carbs": 4, "fat": 5}}
    ests = {"frischkäse": {"kcal": 300, "protein": 6, "carbs": 3, "fat": 30, "unit_grams": {}},
            "nudeln": {"kcal": 350, "protein": 12, "carbs": 70, "fat": 2, "unit_grams": {}}}
    n = products.recipe_nutrition(recipe, prods, ests)
    assert (n["kcal"], n["protein"], n["carbs"], n["fat"]) == (275, 16, 39, 6)  # (200 + 350) / 2 ...
    assert (n["products"], n["estimated"], n["missing"], n["without_amount"]) == (1, 1, ["Safran"], 1)


def test_recipe_nutrition_none_when_nothing_counts():
    assert products.recipe_nutrition({"servings": 1, "ingredients": [{"name": "X", "amount": 1, "unit": "g"}]}, {}, {}) is None


def test_grams_per_spoon_table_matches_the_frontend():
    js = (Path(config.STATIC) / "js" / "units.js").read_text(encoding="utf-8")
    block = re.search(r"GRAMS_PER_EL = \{(.*?)\};", js, re.S).group(1)
    table = {k.strip("'"): int(v) for k, v in re.findall(r"('[^']+'|[\wäöüß]+): (\d+)", block)}
    assert table == products.GRAMS_PER_EL


def test_every_recipe_unit_has_a_way_to_grams():
    """A unit added to the importer's list must be weighed somewhere: fixed, by spoon, or per piece or package."""
    assert set(importer.UNITS) == set(products.FIXED_GRAMS) | {"EL", "TL"} | set(products.COUNTED)


# --- Importer -----------------------------------------------------------------------------------

def test_estimate_ingredients_keeps_only_asked_names(monkeypatch):
    monkeypatch.setattr(importer, "estimate_ingredients", ORIGINAL_ESTIMATE_INGREDIENTS)
    sent = {}

    def call(system, tool, content, missing):
        sent["text"] = content[0]["text"]
        return {"ingredients": [
            {"name": "Zwiebel", "kcal": 40, "protein": "1,2", "carbs": 9, "fat": 0.1,
             "grams_per_unit": [{"unit": "Stk.", "grams": 80}, {"unit": "Bund", "grams": None}]},
            {"name": "Erfunden", "kcal": 1, "protein": 1, "carbs": 1, "fat": 1, "grams_per_unit": []},
            {"name": "Öl", "kcal": 5000, "protein": 0, "carbs": 0, "fat": 100, "grams_per_unit": []}]}
    monkeypatch.setattr(importer, "call_tool", call)
    out = importer.estimate_ingredients([{"name": "Zwiebel", "units": ["Stk."]}, {"name": "Öl", "units": []}])
    assert "Zwiebel (Einheiten: Stk.)" in sent["text"]
    assert out["zwiebel"] == {"name": "Zwiebel", "kcal": 40, "protein": 1.2, "carbs": 9, "fat": 0.1, "unit_grams": {"Stk.": 80}}
    assert out["öl"]["kcal"] is None  # implausible
    assert "erfunden" not in out


def test_read_barcode_keeps_digits(monkeypatch):
    monkeypatch.setattr(importer, "read_barcode", ORIGINAL_READ_BARCODE)
    monkeypatch.setattr(importer, "call_tool", lambda *a: {"code": "4 006040 000006"})
    assert importer.read_barcode(JPEG_B64) == EAN
    monkeypatch.setattr(importer, "call_tool", lambda *a: {"code": None})
    assert importer.read_barcode(JPEG_B64) is None


def test_read_product_sends_the_photos(monkeypatch):
    monkeypatch.setattr(importer, "read_product", ORIGINAL_READ_PRODUCT)
    sent = {}
    monkeypatch.setattr(importer, "call_tool", lambda s, t, content, m: sent.setdefault("content", content) and {"found": True})
    importer.read_product([JPEG_B64, JPEG_B64[:-4]])
    assert [c["source"]["data"] for c in sent["content"] if c["type"] == "image"] == [JPEG_B64, JPEG_B64[:-4]]


# --- API ----------------------------------------------------------------------------------------

def test_create_list_update_delete_product(client):
    p = client.post("/api/products", json=product_body(ean=EAN, portions=[{"name": "1 Scheibe", "grams": 30}])).json()
    assert (p["name"], p["ean"], p["kcal"], p["portions"], p["image"]) == ("Frischkäse light", EAN, 100, [{"name": "1 Scheibe", "grams": 30}], None)
    assert [x["name"] for x in client.get("/api/products").json()] == ["Frischkäse light"]
    r = client.put(f"/api/products/{p['id']}", json=product_body(ean=EAN, name="Frischkäse 0,2 %", kcal=66.66))
    assert (r.json()["name"], r.json()["kcal"]) == ("Frischkäse 0,2 %", 66.7)
    assert client.delete(f"/api/products/{p['id']}").json() == {"ok": True}
    assert client.get(f"/api/products/{p['id']}").status_code == 404


def test_product_validation_is_german(client):
    r = client.post("/api/products", json=product_body(ean="4006040000005", kcal=2000))
    assert r.status_code == 422
    assert r.json()["detail"] == "Ungültige Eingabe: EAN, kcal"


def test_duplicate_ean(client):
    client.post("/api/products", json=product_body(ean=EAN))
    r = client.post("/api/products", json=product_body(ean=EAN, name="Anderes"))
    assert r.status_code == 409 and "Frischkäse light" in r.json()["detail"]


def test_changing_a_product_deleted_meanwhile_leaves_no_picture(client, monkeypatch):
    """BUG-144: deleted by someone else while the picture loads: 404, and its picture isn't stored."""
    pid = client.post("/api/products", json=product_body()).json()["id"]
    real = product_routes.jpeg_of

    def fetch(b):
        assert client.delete(f"/api/products/{pid}").json() == {"ok": True}
        return real(b)
    monkeypatch.setattr(product_routes, "jpeg_of", fetch)
    photo = base64.b64encode(b"\xff\xd8\xff\xe0fake").decode()
    r = client.put(f"/api/products/{pid}", json=product_body(photo=photo))
    assert (r.status_code, r.json()["detail"]) == (404, "Produkt nicht gefunden")
    assert not Path(config.THUMBS, f"p{pid}.jpg").exists()


@pytest.mark.parametrize("change", [False, True], ids=["new", "changed"])
def test_two_saves_of_one_ean_at_once_refuse_the_later_one(client, monkeypatch, change):
    """BUG-092: both requests check the EAN before either saves it; the later one is refused in German, not an error."""
    ids = [client.post("/api/products", json=product_body(name=n)).json()["id"] for n in ("Alt", "Neu")] if change else [None, None]
    free, checked = product_data.duplicate_ean, threading.Barrier(2, timeout=1)

    def check(*a):
        free(*a)
        try:
            checked.wait()  # both have checked, or the other one waits for this save
        except threading.BrokenBarrierError:
            pass
    monkeypatch.setattr(product_data, "duplicate_ean", check)

    def save(pid):
        body = product_body(ean=EAN)
        return client.put(f"/api/products/{pid}", json=body) if change else client.post("/api/products", json=body)
    with ThreadPoolExecutor(2) as pool:
        answers = sorted(pool.map(save, ids), key=lambda r: r.status_code)
    assert [r.status_code for r in answers] == [200, 409], [r.text for r in answers]
    assert answers[1].json()["detail"] == "Dieses Produkt ist schon gespeichert: „Frischkäse light“."
    assert len(db.q("SELECT id FROM products WHERE ean=?", EAN)) == 1


def test_lookup_own_product_first(client, monkeypatch):
    p = client.post("/api/products", json=product_body(ean=EAN)).json()
    monkeypatch.setattr(products, "lookup_off", lambda ean: pytest.fail("asked Open Food Facts"))
    assert client.get(f"/api/products/lookup?ean={EAN}").json()["product"]["id"] == p["id"]


def test_lookup_open_food_facts(client, monkeypatch):
    monkeypatch.setattr(products, "lookup_off", lambda ean: products.off_draft(ean, OFF_PRODUCT))
    assert client.get(f"/api/products/lookup?ean={EAN}").json()["draft"]["name"] == "Frischkäse leicht"
    monkeypatch.setattr(products, "lookup_off", lambda ean: None)
    r = client.get(f"/api/products/lookup?ean={EAN}")
    assert (r.status_code, r.json()["detail"]) == (404, "Produkt nicht gefunden")

    def down(ean):
        raise RuntimeError("Open Food Facts nicht erreichbar: timeout")
    monkeypatch.setattr(products, "lookup_off", down)
    assert client.get(f"/api/products/lookup?ean={EAN}").status_code == 502
    assert client.get("/api/products/lookup?ean=123").status_code == 400


def test_product_picture_from_open_food_facts_only(client, monkeypatch):
    urls = []

    def get(url, **k):
        urls.append(url)
        return FakeResponse(content=JPEG)
    monkeypatch.setattr(product_data.requests, "get", get)
    p = client.post("/api/products", json=product_body(image_url="https://images.openfoodfacts.org/a.jpg")).json()
    assert p["image"].startswith(f"thumbs/p{p['id']}.jpg?v=")
    assert (Path(config.THUMBS) / f"p{p['id']}.jpg").read_bytes() == JPEG
    q = client.post("/api/products", json=product_body(name="B", image_url="https://example.com/a.jpg")).json()
    lookalike = client.post("/api/products", json=product_body(name="C", image_url="https://evilopenfoodfacts.org/a.jpg")).json()
    assert q["image"] is None and lookalike["image"] is None and urls == ["https://images.openfoodfacts.org/a.jpg"]


def test_own_product_photo(client):
    p = client.post("/api/products", json=product_body(photo=base64.b64encode(JPEG).decode())).json()
    assert (Path(config.THUMBS) / f"p{p['id']}.jpg").read_bytes() == JPEG
    r = client.post("/api/products", json=product_body(name="X", photo=base64.b64encode(b"GIF89a").decode()))
    assert r.status_code == 415


def test_read_product_photos(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "read_product", lambda images: {
        "found": True, "name": " Skyr ", "brand": "Arla", "quantity": "450 g", "package_grams": 450,
        "kcal": 63, "protein": "11", "carbs": 4, "fat": 0.2, "saturated_fat": 0.1, "sugar": 4, "fiber": None, "salt": 0.1})
    d = client.post("/api/products/read", json={"images": ["AAA", "BBB"]}).json()["draft"]
    assert (d["name"], d["brand"], d["package_grams"], d["protein"], d["source"]) == ("Skyr", "Arla", 450, 11, "photo")
    monkeypatch.setattr(importer, "read_product", lambda images: {"found": False, "name": ""})
    assert client.post("/api/products/read", json={"images": ["AAA"]}).status_code == 422
    assert client.post("/api/products/read", json={"images": []}).status_code == 422


def test_barcode_from_photo(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "read_barcode", lambda image: EAN)
    assert client.post("/api/products/barcode", json={"image": "AAA"}).json() == {"ean": EAN}
    monkeypatch.setattr(importer, "read_barcode", lambda image: "123")
    r = client.post("/api/products/barcode", json={"image": "AAA"})
    assert r.status_code == 422 and "eintippen" in r.json()["detail"]


def test_plan_entries_carry_the_kcal_of_a_portion(client):
    """Decision 0066: the planner adds them up per day."""
    day = "2026-12-21"
    given = client.post("/api/recipes", json=recipe_body(("Nudeln", None, None), facts={"nutrition": {"kcal": 640}})).json()["id"]
    pid = client.post("/api/products", json=product_body()).json()["id"]
    client.put("/api/ingredients/product", json={"name": "Frischkäse", "product_id": pid})
    calc = client.post("/api/recipes", json=recipe_body(("Frischkäse", 200, "g"), servings=4) | {"title": "Brot"}).json()["id"]
    none = client.post("/api/recipes", json=recipe_body(("Gewürz", None, None)) | {"title": "Ohne"}).json()["id"]
    for rid in (given, calc, none):
        client.post("/api/plan", json={"day": day, "recipe_id": rid})
    client.post("/api/plan", json={"day": day, "title": "Essen bei Oma"})
    got = {e["title"]: e["kcal"] for e in client.get(f"/api/plan?start={day}&days=1").json()}
    assert got == {"Nudeln": 640, "Brot": 50, "Ohne": None, "Essen bei Oma": None}  # 200 g at 100 kcal / 100 g, 4 servings


def test_the_shopping_list_shows_the_linked_product(client):
    """Decision 0066: the product to buy under the item, from the ingredient's link."""
    rid = client.post("/api/recipes", json=recipe_body(("Frischkäse", 200, "g"), ("Nudeln", 500, "g"))).json()["id"]
    pid = client.post("/api/products", json=product_body()).json()["id"]
    client.put("/api/ingredients/product", json={"name": "frischkäse", "product_id": pid})
    client.post("/api/shopping/recipes", json={"recipe_id": rid})
    client.post("/api/shopping", json={"name": "FRISCHKÄSE"})
    items = client.get("/api/shopping").json()["items"]
    assert [(i["name"], i["product"]) for i in items if i["product"]] == [
        ("Frischkäse", {"id": pid, "name": "Frischkäse light", "brand": "Exquisa", "image": None}),
        ("FRISCHKÄSE", {"id": pid, "name": "Frischkäse light", "brand": "Exquisa", "image": None})]
    assert next(i for i in items if i["name"] == "Nudeln")["product"] is None


def test_linked_product_changes_the_recipe_nutrition(client, monkeypatch):
    monkeypatch.setattr(importer, "estimate_ingredients", fake_estimates)
    rid = client.post("/api/recipes", json=recipe_body(("Frischkäse", 200, "g"), ("Nudeln", 200, "g"))).json()["id"]
    nutrition.fill_estimates([client.get(f"/api/recipes/{rid}").json()])
    r = client.get(f"/api/recipes/{rid}").json()
    assert (r["nutrition"]["kcal"], r["nutrition"]["basis"], r["nutrition"]["estimated"]) == (200, "ingredients", 2)
    pid = client.post("/api/products", json=product_body()).json()["id"]
    assert client.put("/api/ingredients/product", json={"name": "frischkäse", "product_id": pid}).status_code == 200
    r = client.get(f"/api/recipes/{rid}").json()
    assert r["ingredients"][0]["product"] == {"id": pid, "name": "Frischkäse light", "brand": "Exquisa", "image": None}
    assert (r["nutrition"]["kcal"], r["nutrition"]["products"], r["nutrition"]["estimated"]) == (200, 1, 1)
    assert client.get("/api/products").json()[0]["ingredients"] == ["frischkäse"]
    client.delete(f"/api/products/{pid}")
    assert client.get(f"/api/recipes/{rid}").json()["ingredients"][0]["product"] is None


def test_link_unknown_product_and_unlink(client):
    assert client.put("/api/ingredients/product", json={"name": "X", "product_id": 99}).status_code == 404
    pid = client.post("/api/products", json=product_body()).json()["id"]
    client.put("/api/ingredients/product", json={"name": "X", "product_id": pid})
    client.put("/api/ingredients/product", json={"name": "x", "product_id": None})
    assert client.get("/api/products").json()[0]["ingredients"] == []


SOURCE_FACTS = {"nutrition": {"kcal": 480, "protein": 22, "carbs": 55, "fat": 14}, "nutrition_estimated": False}


def test_values_of_the_source_stay_until_a_product_is_linked(client, monkeypatch):
    monkeypatch.setattr(importer, "estimate_ingredients", fake_estimates)
    rid = client.post("/api/recipes", json=recipe_body(("Frischkäse", 200, "g"), facts=SOURCE_FACTS)).json()["id"]
    nutrition.fill_estimates([client.get(f"/api/recipes/{rid}").json()])
    assert client.get(f"/api/recipes/{rid}").json()["nutrition"] == {**SOURCE_FACTS["nutrition"], "basis": "source"}
    pid = client.post("/api/products", json=product_body()).json()["id"]
    client.put("/api/ingredients/product", json={"name": "Frischkäse", "product_id": pid})
    assert client.get(f"/api/recipes/{rid}").json()["nutrition"]["basis"] == "ingredients"


def test_whole_dish_guess_stays_while_ingredients_are_missing(client):
    facts = {**SOURCE_FACTS, "nutrition_estimated": True}
    rid = client.post("/api/recipes", json=recipe_body(("Frischkäse", 200, "g"), ("Tomaten", 1, "Dose"), facts=facts)).json()["id"]
    db.q("INSERT INTO ingredient_estimates(key,name,kcal,protein,carbs,fat,unit_grams) VALUES('frischkäse','Frischkäse',100,1,1,1,'{}')")
    assert client.get(f"/api/recipes/{rid}").json()["nutrition"]["basis"] == "estimate"


def test_fill_estimates_asks_once_per_name_and_unit(client, monkeypatch):
    asked = []

    def estimate(items):
        asked.append(items)
        return {"zwiebel": {"name": "Zwiebel", "kcal": 40, "protein": 1, "carbs": 9, "fat": 0, "unit_grams": {}}}
    monkeypatch.setattr(importer, "estimate_ingredients", estimate)
    for _ in range(2):
        client.post("/api/recipes", json=recipe_body(("Zwiebel", 2, "Stk."), ("Mehl", 100, "g"), ("Salz", None, None)))
    recipes = [nutrition.with_nutrition(parse_recipe(r)) for r in db.q("SELECT * FROM recipes")]
    assert nutrition.fill_estimates(recipes) == 2
    assert sorted(asked[0], key=lambda i: i["name"]) == [{"name": "Mehl", "units": []}, {"name": "Zwiebel", "units": ["Stk."]}]
    assert nutrition.fill_estimates(recipes) == 0  # unknown weight and unknown "Mehl" are remembered
    row = db.q("SELECT * FROM ingredient_estimates WHERE key='zwiebel'")[0]
    assert json.loads(row["unit_grams"]) == {"Stk.": None}


def test_import_fills_ingredient_values(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: {
        "title": "Suppe", "servings": 2, "steps": ["Kochen"], "source_url": None,
        "ingredients": [{"name": "Linsen", "amount": 200, "unit": "g", "category": "Sonstiges"}]})
    monkeypatch.setattr(importer, "estimate_ingredients", fake_estimates)
    rid = client.post("/api/recipes/import", json={"caption": "Suppe"}).json()["id"]
    assert client.get(f"/api/recipes/{rid}").json()["nutrition"]["kcal"] == 100


def test_import_succeeds_when_values_fail(client, monkeypatch, claude_key):
    monkeypatch.setattr(importer, "import_one", lambda *a, **k: {
        "title": "Suppe", "servings": 2, "steps": [], "source_url": None,
        "ingredients": [{"name": "Linsen", "amount": 200, "unit": "g", "category": "Sonstiges"}]})
    assert client.post("/api/recipes/import", json={"caption": "Suppe"}).status_code == 200


def test_merge_moves_the_product_link(client):
    client.post("/api/recipes", json=recipe_body(("Frischkäse light", 100, "g")))
    pid = client.post("/api/products", json=product_body()).json()["id"]
    client.put("/api/ingredients/product", json={"name": "Frischkäse light", "product_id": pid})
    client.post("/api/ingredients/merge", json={"names": ["Frischkäse light"], "target": "Frischkäse"})
    assert sorted(client.get("/api/products").json()[0]["ingredients"]) == ["Frischkäse", "Frischkäse light"]


def test_backup_round_trip_with_products(client, tmp_path):
    pid = client.post("/api/products", json=product_body(ean=EAN, photo=base64.b64encode(JPEG).decode())).json()["id"]
    client.put("/api/ingredients/product", json={"name": "Frischkäse", "product_id": pid})
    backup = client.get("/api/backup").json()
    assert backup["products"][0]["links"] == ["Frischkäse"] and backup["products"][0]["photo"]
    client.delete(f"/api/products/{pid}")
    assert client.post("/api/backup", json=backup).status_code == 200
    client.post("/api/backup", json=backup)  # twice: no duplicate
    [p] = client.get("/api/products").json()
    assert (p["ean"], p["ingredients"]) == (EAN, ["Frischkäse"])
    assert (Path(config.THUMBS) / f"p{p['id']}.jpg").read_bytes() == JPEG


def test_a_restore_that_fails_partway_leaves_nothing_behind(client, monkeypatch):
    """Review BE-5: the recipe and product pictures written during a restore are removed with its rollback."""
    from app import backup as backup_service
    rid = client.post("/api/recipes", json=recipe_body(("Frischkäse", 100, "g"))).json()["id"]
    client.put(f"/api/recipes/{rid}/photo", content=JPEG, headers={"Content-Type": "image/jpeg"})
    client.post("/api/products", json=product_body(ean=EAN, photo=JPEG_B64))
    backup = client.get("/api/backup").json()
    db.q("DELETE FROM recipes")
    db.q("DELETE FROM products")
    for f in Path(config.THUMBS).glob("*.jpg"):
        f.unlink()

    def fail(*a, **k):
        raise RuntimeError("disk full")
    restore_planning = backup_service.restore_planning
    monkeypatch.setattr(backup_service, "restore_planning", fail)  # the last step of the restore
    with pytest.raises(RuntimeError):
        client.post("/api/backup", json=backup)
    assert db.q("SELECT id FROM recipes") == [] and db.q("SELECT id FROM products") == []
    assert [f.name for f in Path(config.THUMBS).iterdir() if f.suffix in (".jpg", ".tmp")] == []
    monkeypatch.setattr(backup_service, "restore_planning", restore_planning)
    assert client.post("/api/backup", json=backup).json()["added"] == 1
    assert sorted(f.suffix for f in Path(config.THUMBS).glob("*.jpg")) == [".jpg", ".jpg"]


def test_facts_status_counts_recipes_without_ingredient_values(client, monkeypatch, claude_key):
    client.post("/api/recipes", json=recipe_body(("Linsen", 200, "g"), facts=SOURCE_FACTS))
    assert client.get("/api/facts").json()["missing"] == 1
    monkeypatch.setattr(importer, "estimate_ingredients", fake_estimates)
    client.post("/api/facts")
    state.facts_filler.join()
    assert client.get("/api/facts").json()["missing"] == 0


def test_recipe_nutrition_leaves_out_values_a_product_lacks():
    recipe = {"servings": 1, "ingredients": [{"name": "Hack", "amount": 100, "unit": "g"}]}
    n = products.recipe_nutrition(recipe, {"hack": {"kcal": 120, "protein": 21, "carbs": None, "fat": None}}, {})
    assert (n["kcal"], n["protein"], n["carbs"], n["fat"]) == (120, 21, None, None)


def test_ingredients_without_product_and_those_that_need_none(client):
    """Decision 0079: "Zutaten ohne Produkt", the most used first; "Kein Produkt nötig" takes one off the list,
    a link too (and ends the mark); the marks go into the backup."""
    for title in ("Suppe", "Eintopf"):
        client.post("/api/recipes", json=recipe_body(("Lauch", 1, "Stk."), ("Salz", 1, "Prise")) | {"title": title})
    client.post("/api/recipes", json=recipe_body(("Frischkäse", 200, "g")))
    missing = lambda: [(i["name"], i["recipes"]) for i in client.get("/api/ingredients/unlinked").json()["missing"]]  # noqa: E731
    assert missing() == [("Lauch", 2), ("Salz", 2), ("Frischkäse", 1)]

    assert client.put("/api/ingredients/loose", json={"name": "salz", "loose": True}).json() == {"name": "salz", "loose": True}
    assert missing() == [("Lauch", 2), ("Frischkäse", 1)]
    assert client.get("/api/ingredients/unlinked").json()["loose"] == ["salz"]
    pid = client.post("/api/products", json=product_body()).json()["id"]
    client.put("/api/ingredients/product", json={"name": "Frischkäse", "product_id": pid})
    assert missing() == [("Lauch", 2)]

    backup = client.get("/api/backup").json()
    assert backup["loose"] == ["salz"]
    client.put("/api/ingredients/loose", json={"name": "Salz", "loose": False})
    assert missing() == [("Lauch", 2), ("Salz", 2)]
    client.post("/api/backup", json=backup)
    assert missing() == [("Lauch", 2)]

    client.put("/api/ingredients/loose", json={"name": "Lauch", "loose": True})
    client.put("/api/ingredients/product", json={"name": "Lauch", "product_id": pid})  # a product after all
    assert client.get("/api/ingredients/unlinked").json() == {"missing": [], "loose": ["salz"]}
    r = client.put("/api/ingredients/loose", json={"name": "", "loose": True})
    assert r.status_code == 422
