"""api/link/...: the Essensplaner's calls over the internal network (decisions 0042, 0044).

Only the Essensplaner may call these: the only_ingress middleware refuses everyone else already, and
this router's dependency says so again here. The Essensplaner forwards the HA user's headers, so the
person is the one who tapped in the Essensplaner. Some handlers are the app's own (products, deleting
an entry), registered here a second time; the others exist only for the Essensplaner.
"""
import json
import uuid
from datetime import date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app import products, state
from app.catalog import insert_product
from app.db import q, run, tx
from app.diary import entry_out, insert_entry, own_entry, stamp
from app.models import EatenIn, MoveIn
from app.nutrition import PORTION, portion_basis
from app.persons import Person
from app.planner import MEAL_SLOTS, SLOT_TIME, planner_image
from app.profiles import profile_of, slot_at
from app.routes import diary as diary_routes
from app.routes import products as product_routes


def only_planner(request: Request):
    """Refuses callers other than the Essensplaner (as only_ingress does for these paths)."""
    if not state.PLANNER.admits(request.url.path, request.client.host if request.client else ""):
        raise HTTPException(403, "Nur der Essensplaner darf das.")


router = APIRouter(prefix="/api/link", dependencies=[Depends(only_planner)])

# The app's own handlers, for the Essensplaner too (its ingredient links to the products here).
router.add_api_route("/products", product_routes.list_products, methods=["GET"])
router.add_api_route("/products/lookup", product_routes.lookup_product, methods=["GET"])
router.add_api_route("/products", product_routes.create_product, methods=["POST"])
router.add_api_route("/products/{pid}", product_routes.product, methods=["GET"])
router.add_api_route("/products/{pid}", product_routes.update_product, methods=["PUT"])
router.add_api_route("/products/{pid}", product_routes.delete_product, methods=["DELETE"])
router.add_api_route("/entries/{eid}", diary_routes.delete_entry, methods=["DELETE"])


@router.post("/eaten")
def record_eaten(b: EatenIn, me: Person):
    """A diary entry for "Gegessen?"; a plan entry already recorded for this person gives that entry (also
    for a double tap or a retry at the same moment: checked and inserted in one transaction)."""
    if b.day == date.today():
        clock = datetime.now().strftime("%H:%M")
        slot = MEAL_SLOTS.get(b.meal) or slot_at(clock, profile_of(me["id"]))
    else:
        slot = MEAL_SLOTS.get(b.meal, "evening")
        clock = SLOT_TIME[slot]
    basis = portion_basis({k: getattr(b, k) for k in products.MACROS})
    v = dict(person_id=me["id"], day=b.day.isoformat(), time=clock, slot=slot, product_id=None, recipe_id=None,
             planner_recipe_id=b.recipe_id, plan_id=b.plan_id, name=b.name, brand=None, image=planner_image(b.thumbnail),
             amount=b.portions, unit="portion", portion=PORTION, grams=None, basis=json.dumps(basis, ensure_ascii=False),
             **products.values_of(basis, b.portions * 100))
    eid = str(uuid.uuid4())
    with tx(immediate=True) as c:
        if b.plan_id is not None and (done := run(c, "SELECT * FROM entries WHERE person_id=? AND plan_id=? AND deleted=0", me["id"], b.plan_id)):
            return entry_out(done[0])
        insert_entry(c, eid, v, stamp())
        return entry_out(own_entry(c, me, eid))


@router.get("/eaten")
def eaten(me: Person, plans: Annotated[str, Query(max_length=4000, pattern=r"^[0-9,]*$")] = ""):
    """{plan id: entry id} of the given plan entries this person recorded (and didn't delete)."""
    ids = [int(x) for x in plans.split(",") if x][:500]
    if not ids:
        return {}
    rows = q(f"SELECT id, plan_id FROM entries WHERE person_id=? AND deleted=0 AND plan_id IN ({','.join('?' * len(ids))})",
             me["id"], *ids)
    return {str(r["plan_id"]): r["id"] for r in rows}


@router.post("/products/import")
def import_products(b: MoveIn):
    """The Essensplaner's products, moved here once: {ids: {its id: id here}}. A product with the same EAN
    (or without EAN, the same name and brand) is already here and is used as it is."""
    ids = {}
    for p in b.products:
        same = (q("SELECT id FROM products WHERE ean=?", p.ean) if p.ean else
                q("SELECT id FROM products WHERE ean IS NULL AND name=? COLLATE NOCASE AND coalesce(brand,'')=? COLLATE NOCASE",
                  p.name, p.brand or ""))
        if same:
            ids[str(p.ref)] = same[0]["id"]
            continue
        p = p.model_copy(update={"image_url": None})
        try:
            ids[str(p.ref)] = insert_product(p)
        except HTTPException:  # a broken picture: the product comes without it
            ids[str(p.ref)] = insert_product(p.model_copy(update={"photo": None}))
    return {"ids": ids}
