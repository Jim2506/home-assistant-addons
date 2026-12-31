"""Nutrition arithmetic: sums of entries, the basis of a recipe or a portion, the BMI."""
from app import products

BASIS_KEYS = (*products.NUTRIENTS, "portions", "piece_grams", "package_grams")
PORTION = "Portion"  # the unit name of a recipe's portion in the diary


def totals(entries):
    """Sum per nutrient; a nutrient unknown for an entry counts as 0 (the app shows kcal and macros)."""
    return {k: products.tenths(sum(e[k] or 0 for e in entries)) for k in products.NUTRIENTS}


def recipe_out(r, items, me, shares=()):
    """A recipe with its values: totals, per portion, and basis (per 100 g, as a product's, for the diary)."""
    # A quick item (no product, decision 0075) has its values per piece ("100 g" of a portion basis) and no weight.
    vals = [products.values_of(i["basis"], i["amount"] * 100 if i["basis"].get("per_portion") else i["grams"]) for i in items]
    total = {k: round(sum(v[k] or 0 for v in vals), 1) for k in products.NUTRIENTS}
    grams = r["total_grams"] or round(sum(i["grams"] for i in items), 1)
    portion_grams = round(grams / r["servings"], 1) if grams else None
    per100 = {k: round(total[k] * 100 / grams, 3) if grams else None for k in products.NUTRIENTS}
    mine = r["owner_id"] == me["id"]
    per_portion = {k: round(total[k] / r["servings"], 1) for k in products.NUTRIENTS}
    # Without any weight (only quick items): entered in portions, like an Essensplaner recipe.
    basis = ({**per100, "portions": [{"name": PORTION, "grams": portion_grams}] if portion_grams else [],
              "piece_grams": None, "package_grams": None} if grams else portion_basis(per_portion))
    return {
        "id": r["id"], "recipe": True, "name": r["name"], "servings": r["servings"], "total_grams": r["total_grams"],
        "grams": grams, "portion_grams": portion_grams, "owner": {"id": r["owner_id"], "name": r["owner_name"]},
        "mine": mine, "shared_all": bool(r["shared_all"]), "shared_with": list(shares) if mine else [],
        "favorite": bool(r["favorite"]), "updated": r["updated"], "image": r.get("image"),
        "totals": total, "per_portion": per_portion, "basis": basis,
        "items": [{**{k: i[k] for k in ("pos", "product_id", "name", "brand", "image", "amount", "unit", "portion", "grams", "basis")},
                   "quick": bool(i["basis"].get("per_portion")), **v} for i, v in zip(items, vals, strict=True)],
    }


def portion_basis(per_portion):
    """A basis whose "100 g" are one portion (per_portion): the diary scales it like a product's, but
    shows no grams, since the weight of a portion isn't known."""
    return {**{k: per_portion.get(k) for k in products.NUTRIENTS}, "portions": [{"name": PORTION, "grams": 100}],
            "piece_grams": None, "package_grams": None, "per_portion": True}


def bmi(weight, height_cm):
    return products.tenths(weight / (height_cm / 100) ** 2) if weight and height_cm else None
