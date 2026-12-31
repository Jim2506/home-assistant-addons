"""Request bodies of the API (Pydantic) and the German labels of their fields."""
import re
from datetime import UTC, date, datetime
from typing import Annotated, Literal
from urllib.parse import urlparse

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, field_validator

from app import importer
from app.names import name_key
from app.product_data import PortionIn, ProductIn, RequiredText, Text  # noqa: F401  (PortionIn: re-exported with ProductIn)

IngredientName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
TagName = Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]
CollectionName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
PlanTitle = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]

MEALS = ("Frühstück", "Mittag", "Abend")  # optional slot of a plan entry, in day order


def unique_names(names):
    """Without empty names and case-insensitive duplicates, first spelling kept."""
    seen, result = set(), []
    for n in names:
        if n and name_key(n) not in seen:
            seen.add(name_key(n))
            result.append(n)
    return result


# A link typed without scheme ("www.chefkoch.de/…", "instagram.com/reel/…"): a host name with a dot first.
HOST_FIRST = re.compile(r"^[\w-]+(\.[\w-]+)+(:\d+)?([/?#]|$)")


def http_link(v):
    """A link to keep and show: http(s) only (a javascript: link must never be stored);
    one without scheme that starts with a host name gets https:// (BUG-009)."""
    v = (v or "").strip() or None
    if v and HOST_FIRST.match(v):
        v = "https://" + v
    if v and urlparse(v).scheme not in ("http", "https"):
        raise ValueError("only http(s) links")
    return v


# --- Recipes and imports -------------------------------------------------------

class ImportIn(BaseModel):
    url: str | None = None
    caption: Annotated[str, StringConstraints(max_length=importer.CAPTION_LIMIT)] | None = None
    collection: Text = "Unsortiert"
    force: bool = False  # import even if the link is already saved
    # Photos/screenshots of a recipe as base64 JPEGs (the frontend scales them down).
    images: list[Annotated[str, StringConstraints(max_length=4_000_000)]] | None = Field(None, max_length=importer.MAX_IMAGES)

    http_only = field_validator("url")(classmethod(lambda cls, v: http_link(v)))


class IngredientIn(BaseModel):
    """Same shape the importer produces, so manual and imported recipes are interchangeable."""
    name: RequiredText
    amount: float | None = Field(None, ge=0)
    unit: Literal[tuple(importer.UNITS)] | None = None
    note: Text | None = None  # variant that matters when buying ("light"); shown on the shopping list
    prep: Text | None = None  # preparation hint ("gewürfelt"); only shown in the recipe
    # None: automatic (decision 0076), from the same name in other recipes or asked from the model on saving
    category: Literal[tuple(importer.CATEGORIES)] | None = "Sonstiges"
    # From the editor: the name this row has in the stored recipe, null for one added there (tidy.renamed);
    # never stored. No limit that refuses: older versions stored longer names than RequiredText allows.
    old_name: str | None = Field(None, exclude=True)

    @field_validator("old_name")
    @classmethod
    def no_name_that_long(cls, v):
        return v if v and len(v) <= 2000 else None

    @field_validator("note", "prep")
    @classmethod
    def empty_note_is_none(cls, v):
        return v or None


class NutritionIn(BaseModel):
    """Per serving."""
    kcal: int | None = Field(None, ge=0, le=10000)
    protein: int | None = Field(None, ge=0, le=1000)
    carbs: int | None = Field(None, ge=0, le=1000)
    fat: int | None = Field(None, ge=0, le=1000)


class FactsIn(BaseModel):
    """Times and nutrition (decision 0033); *_estimated: guessed by the model, not from the source."""
    prep_minutes: int | None = Field(None, ge=0, le=10000)
    cook_minutes: int | None = Field(None, ge=0, le=10000)
    times_estimated: bool = False
    nutrition: NutritionIn | None = None
    nutrition_estimated: bool = False


class RecipeIn(BaseModel):
    """Manual creation and full edit of a recipe (thumbnail is kept as is)."""
    title: RequiredText
    servings: int = Field(ge=1, le=100)
    collection: Text = "Unsortiert"
    source_url: str | None = None
    ingredients: list[IngredientIn] = Field(default_factory=list, max_length=200)
    steps: list[str] = Field(default_factory=list, max_length=100)
    tags: list[TagName] | None = Field(None, max_length=20)  # None keeps the stored tags
    facts: FactsIn | None = None  # omitted: kept; null or no values: removed
    tidied: bool | None = None  # true: the editor took the tidied ingredients (decision 0068); else kept
    also_in: list[CollectionName] | None = Field(None, max_length=50)  # other collections (0071); None keeps them
    # The seasons it fits (0078); [] or all four: the whole year. Omitted: kept; null: to be determined again.
    seasons: list[Literal[tuple(importer.SEASONS)]] | None = Field(None, max_length=4)

    @field_validator("tags")
    @classmethod
    def clean_tags(cls, v):
        return None if v is None else unique_names(v)

    @field_validator("collection")
    @classmethod
    def default_collection(cls, v):
        return v or "Unsortiert"

    @field_validator("steps")
    @classmethod
    def drop_empty_steps(cls, v):
        return [s.strip() for s in v if s.strip()]

    http_only = field_validator("source_url")(classmethod(lambda cls, v: http_link(v)))


class NotesIn(BaseModel):
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""


class TimerIn(BaseModel):
    """A cooking timer the browser started (decision 0062)."""
    seconds: int = Field(ge=1, le=24 * 3600)
    label: str = Field(min_length=1, max_length=40)
    recipe: str = Field("", max_length=200)


class RatingIn(BaseModel):
    rating: int | None = Field(None, ge=1, le=5)  # None removes the rating


# --- Plan ----------------------------------------------------------------------

class PlanIn(BaseModel):
    """One day, or several days, servings each (default: the recipe's). meal_prep: servings cooked once on the
    first day; the other days eat what is left after the household ate (decisions 0028, 0078).
    Instead of recipe_id a title: an entry without recipe, only as a reminder (decision 0035)."""
    day: date | None = None
    days: list[date] | None = Field(None, max_length=14)
    recipe_id: int | None = None
    title: PlanTitle | None = None
    servings: int | None = Field(None, ge=1, le=100)
    meal_prep: bool = False
    meal: Literal[MEALS] | None = None
    leftover_of: int | None = None  # one day only: eats the leftovers of this entry ("Reste einplanen", undo of a delete)


class PlanMoveIn(BaseModel):
    day: date | None = None
    title: PlanTitle | None = None  # entries without recipe only
    # Ingredients in the freezer for this entry (decision 0036); None keeps, [] clears. Recipe entries only.
    thaw: list[IngredientName] | None = Field(None, max_length=50)
    servings: int | None = Field(None, ge=1, le=100)
    meal: Literal[(*MEALS, "")] | None = None  # "" removes the slot, None keeps it
    leftover_of: int | None = None  # eats the leftovers of this cook day again (undo of removing the cook day)


class PlanFillIn(BaseModel):
    """Fill the free days of [start, start + days) from today on (decisions 0064, 0073)."""
    start: date
    days: int = Field(7, ge=1, le=14)
    collections: list[CollectionName] = Field(default_factory=list, max_length=50)  # empty: all
    meal: Literal[MEALS] | None = None  # the slot of the new entries
    servings: int | None = Field(None, ge=1, le=100)  # for every new entry; None: the recipe's


class HouseholdIn(BaseModel):
    persons: int | None = Field(None, ge=1, le=20)  # None: each recipe's own servings (decision 0074)


class PlanMoreIn(BaseModel):
    servings: int = Field(ge=1, le=100)  # cooked in addition (decision 0078)


class PlanSwapIn(BaseModel):
    skip: list[int] = Field(default_factory=list, max_length=200)  # recipes offered before for this entry


class PlanCopyIn(BaseModel):
    source: date  # first day of the week to copy
    target: date  # first day it is copied to
    days: int = Field(7, ge=1, le=31)


# --- Shopping list and pantry ----------------------------------------------------

class ListServingsIn(BaseModel):
    servings: int | None = Field(None, ge=1, le=100)
    excluded: list[IngredientName] | None = Field(None, max_length=200)


class ListRecipeIn(BaseModel):
    """Either a plan entry, or a recipe (with optional servings) without plan entry.
    excluded: ingredient names left off the list; None = the pantry staples."""
    plan_id: int | None = None
    recipe_id: int | None = None
    servings: int | None = Field(None, ge=1, le=100)
    excluded: list[IngredientName] | None = Field(None, max_length=200)


class PantryIn(BaseModel):
    name: IngredientName
    have: bool


class RangeIn(BaseModel):
    start: date  # inclusive
    end: date  # exclusive


class ChangeIn(BaseModel):
    """A change from the app's shopping list queue. change_id: the app's id of it, so one sent again is applied once
    (decision 0103); None: always applied."""
    change_id: Annotated[str, StringConstraints(min_length=1, max_length=100)] | None = None


class ItemIn(ChangeIn):
    name: str = Field(max_length=200)


class ItemEditIn(BaseModel):
    """An item of the list, addressed by name (all its units, as the app shows it as one row; decision 0077).
    category: for the name everywhere. amount and unit, when sent: the item's new quantity (None: none)."""
    name: RequiredText
    category: Literal[tuple(importer.CATEGORIES)] | None = None
    amount: float | None = Field(None, ge=0, le=1_000_000)
    unit: Literal[tuple(importer.UNITS)] | None = None


class RestoreRecipeIn(BaseModel):
    """A recipe that was on the list, as the delete answered it."""
    plan_id: int | None = None
    recipe_id: int
    servings: int = Field(ge=1, le=1000)
    excluded: list[RequiredText] = Field([], max_length=200)  # keys: ß is ss there, so longer than the name (BUG-194)


class RestoreItemIn(BaseModel):
    """An item that was on the list. manual=False: derived from a recipe, only its state is restored. if_gone: that
    state is for an item not on the list now; one that is keeps the state it has, though the restored recipes need
    more of it (the undo of removing a planned meal, BUG-171)."""
    name: RequiredText
    amount: float | None = Field(None, ge=0, le=1_000_000)
    unit: Text | None = None
    category: Text | None = None
    category_pending: AwareDatetime | None = None  # waiting for its category since then (decision 0077)
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500_000)] | None = None  # all recipes' notes joined (BUG-194)
    to_taste: bool = False
    checked: bool = False
    manual: bool = False
    cleared: bool = False
    if_gone: bool = False

    @field_validator("category_pending", mode="before")
    @classmethod
    def _only_in_the_app(cls, v):
        """The app marks an item it has added with 1 until it has fetched the list."""
        return datetime.now(UTC) if v == 1 else v

    @field_validator("category_pending")
    @classmethod
    def _in_utc_and_past(cls, v):
        """As it is stored; an item waiting since a time to come would never be sorted in."""
        try:
            return v and min(v.astimezone(UTC), datetime.now(UTC))
        except OverflowError as e:
            raise ValueError("no such time in UTC") from e


class RestoreIn(ChangeIn):
    """Undo of a removal from the shopping list (decision 0048)."""
    recipes: list[RestoreRecipeIn] = Field([], max_length=200)
    items: list[RestoreItemIn] = Field([], max_length=2000)


class ItemKeyIn(BaseModel):
    """An item of the list addressed by (name, unit): item ids change on every rebuild_list()."""
    name: RequiredText
    unit: Text | None = None


class CheckByKeyIn(ItemKeyIn, ChangeIn):
    checked: bool


class ClearIn(ChangeIn):
    """"Erledigte entfernen": the items the app showed as checked (BUG-167)."""
    items: list[ItemKeyIn] = Field(max_length=2000)


# --- Products (decision 0034) ------------------------------------------------------

class ProductPhotosIn(BaseModel):
    images: list[Annotated[str, StringConstraints(max_length=4_000_000)]] = Field(min_length=1, max_length=2)


class BarcodePhotoIn(BaseModel):
    image: Annotated[str, StringConstraints(max_length=4_000_000)]


class ProductLinkIn(BaseModel):
    name: IngredientName
    product_id: int | None = None  # None removes the link
    store: str | None = None  # where the product is from (tracker_bridge.check_store)


class LooseIn(BaseModel):
    """An ingredient that needs no product (decision 0079): Lauch from the market, salt; general values do."""
    name: IngredientName
    loose: bool


# --- Ernährungstagebuch (decision 0042) ----------------------------------------------

class EatenIn(BaseModel):
    """A planned meal (plan_id) or, from the cooking mode, a recipe (recipe_id) eaten today. kcal: per
    portion, for a meal without known values (asked in the app)."""
    plan_id: int | None = None
    recipe_id: int | None = None
    kcal: float | None = Field(None, ge=0, le=20000)


# --- Collections and ingredients -------------------------------------------------------

class CollectionIn(BaseModel):
    name: CollectionName


class TidyIn(BaseModel):
    """The editor's ingredients to tidy with today's rules (decision 0068)."""
    ingredients: list[IngredientIn] = Field(min_length=1, max_length=200)


class BulkIn(BaseModel):
    """A run over many recipes: batch = through the Batch API, half the price, within 24 hours (decision 0069)."""
    batch: bool = False


class NotDuplicateIn(BaseModel):
    a: int
    b: int


class MergeIn(BaseModel):
    names: Annotated[list[IngredientName], Field(min_length=1)]
    target: IngredientName


# --- Backup (decision 0029) -------------------------------------------------------------

BACKUP_FORMAT = "essensplaner"


class BackupRecipe(RecipeIn):
    id: int | None = None  # its id when saved: the plan and the shopping list of the file refer to it (version 2)
    rating: int | None = Field(None, ge=1, le=5)
    notes: Annotated[str, StringConstraints(max_length=2000)] | None = None
    photo: str | None = None  # base64 JPEG of an own or downloaded picture
    servings_guessed: bool = False


class BackupProduct(ProductIn):
    links: list[IngredientName] = Field(default_factory=list, max_length=500)  # linked ingredient names
    # A backup made while the products live in the Ernährungstagebuch also has its estimated and general foods.
    source: Literal["openfoodfacts", "photo", "manual", "estimate", "generic"] = "manual"


class BackupPlanEntry(BaseModel):
    """A plan entry; id, recipe and leftover_of are the ids in the file (decision 0065)."""
    id: int
    day: date
    recipe: int | None = None
    servings: int | None = Field(None, ge=1, le=100)
    leftover_of: int | None = None
    meal: Literal[MEALS] | None = None
    title: PlanTitle | None = None
    thaw: list[IngredientName] = Field(default_factory=list, max_length=50)


class BackupList(BaseModel):
    """The shopping list as the undo of "Liste leeren" keeps it; plan_id and recipe_id are ids in the file."""
    recipes: list[RestoreRecipeIn] = Field(default_factory=list, max_length=2000)
    items: list[RestoreItemIn] = Field(default_factory=list, max_length=5000)


class BackupEstimate(BaseModel):
    """Estimated nutrition per 100 g of an ingredient without product, and grams per unit (decision 0034)."""
    name: RequiredText  # as long as an ingredient's (BUG-194)
    kcal: float | None = Field(None, ge=0, le=10000)
    protein: float | None = Field(None, ge=0, le=1000)
    carbs: float | None = Field(None, ge=0, le=1000)
    fat: float | None = Field(None, ge=0, le=1000)
    unit_grams: dict[Annotated[str, StringConstraints(max_length=40)], Annotated[float, Field(ge=0, le=100000)] | None] = \
        Field(default_factory=dict, max_length=50)


class BackupCount(BaseModel):
    """An item added to the list by hand, and how often (the "Häufig" suggestions); its learned category (0077).
    Count 0: a name whose category was only chosen on the list."""
    name: RequiredText
    count: int = Field(ge=0, le=1_000_000)
    category: Literal[tuple(importer.CATEGORIES)] | None = None


class BackupIn(BaseModel):
    """Version 1: recipes, collections, pantry staples and products (decisions 0029, 0034). Version 2 adds
    the plan, the shopping list, the estimates and the items added by hand (decision 0065)."""
    format: Literal[BACKUP_FORMAT]
    version: int = Field(1, ge=1, le=2)
    recipes: list[BackupRecipe] = Field(max_length=10000)
    collections: list[Text] = Field(default_factory=list, max_length=1000)
    pantry: list[IngredientName] = Field(default_factory=list, max_length=10000)
    loose: list[IngredientName] = Field(default_factory=list, max_length=10000)  # ingredients without a product (0079)
    products: list[BackupProduct] = Field(default_factory=list, max_length=10000)
    plan: list[BackupPlanEntry] = Field(default_factory=list, max_length=100000)
    shopping: BackupList = Field(default_factory=BackupList)
    estimates: list[BackupEstimate] = Field(default_factory=list, max_length=20000)
    manual_history: list[BackupCount] = Field(default_factory=list, max_length=10000)


# German labels for validation errors; FastAPI's default messages are English.
FIELD_LABELS = {
    "seconds": "Dauer", "label": "Bezeichnung", "recipe": "Rezept", "loose": "Kein Produkt nötig",
    "title": "Titel", "servings": "Portionen", "collection": "Sammlung", "source_url": "Quelle",
    "ingredients": "Zutaten", "steps": "Zubereitung", "name": "Name", "amount": "Menge", "unit": "Einheit",
    "note": "Hinweis", "category": "Kategorie", "day": "Datum", "recipe_id": "Rezept", "plan_id": "Planeintrag",
    "start": "Start", "end": "Ende", "days": "Tage", "checked": "Abgehakt", "url": "Link", "caption": "Text",
    "names": "Zutaten", "target": "Neuer Name", "rating": "Bewertung", "prep": "Zubereitungshinweis",
    "tags": "Schlagwörter", "force": "Trotzdem importieren", "meal_prep": "Meal Prep",
    "source": "Quellwoche", "leftover_of": "Kochtag", "images": "Bilder", "meal": "Mahlzeit", "notes": "Notizen",
    "old_name": "Bisheriger Name", "tidied": "Aufgeräumt", "a": "Rezept", "b": "Rezept", "batch": "Batch", "also_in": "Auch in",
    "facts": "Zeiten und Nährwerte", "prep_minutes": "Arbeitszeit", "cook_minutes": "Koch-/Backzeit", "kcal": "kcal",
    "protein": "Eiweiß", "carbs": "Kohlenhydrate", "fat": "Fett", "excluded": "Weggelassene Zutaten", "have": "Vorrat",
    "recipes": "Rezepte", "skip": "Schon vorgeschlagen",
    "format": "Format", "ean": "EAN", "brand": "Marke", "quantity": "Füllmenge", "package_grams": "Packungsgewicht",
    "piece_grams": "Gewicht pro Stück", "saturated_fat": "Gesättigte Fettsäuren", "sugar": "Zucker",
    "fiber": "Ballaststoffe", "salt": "Salz", "portions": "Portionen", "grams": "Gramm", "image_url": "Bild",
    "photo": "Foto", "product_id": "Produkt", "store": "Herkunft",
    "thaw": "Im Tiefkühler", "image": "Foto", "products": "Produkte", "links": "Zutaten",
    "eid": "Eintrag", "items": "Artikel", "to_taste": "Nach Belieben", "manual": "Von Hand", "cleared": "Entfernt",
    "if_gone": "Nur wenn nicht auf der Liste",
    "id": "Nummer", "version": "Version", "plan": "Plan", "shopping": "Einkaufsliste", "estimates": "Nährwert-Schätzungen",
    "unit_grams": "Gramm pro Einheit", "manual_history": "Häufig von Hand", "count": "Anzahl",
    "servings_guessed": "Portionen geschätzt", "collections": "Sammlungen", "persons": "Personen", "seasons": "Saison",
    "category_pending": "Wartet auf Kategorie", "change_id": "Änderung",
}
