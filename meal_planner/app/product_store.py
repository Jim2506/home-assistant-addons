"""The add-on's own products (decision 0034) with the ingredient names linked to them; the columns, pictures and
saving are in the shared product_data.py."""
import json

from app.db import q


def product_out(p):
    p = dict(p)
    p["portions"] = json.loads(p.get("portions") or "[]")
    return p


def local_products():
    """The own products by name, each with the ingredient names it is linked to; store: see tracker_bridge."""
    links = {}
    for row in q("SELECT name, product_id FROM ingredient_products ORDER BY name"):
        links.setdefault(row["product_id"], []).append(row["name"])
    return [{**product_out(p), "ingredients": links.get(p["id"], []), "store": "own"}
            for p in q("SELECT * FROM products ORDER BY name COLLATE NOCASE, brand COLLATE NOCASE")]
