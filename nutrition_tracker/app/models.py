"""Request bodies and field types of the API, and the German labels of their fields."""
import json
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, field_validator

from app import products
from app.product_data import PortionIn, ProductIn, RequiredText, Text  # noqa: F401  (PortionIn: re-exported with ProductIn)

SLOTS = ("morning", "noon", "evening")  # Frühstück, Mittag, Abend
DEFAULT_SLOT_START = {"noon": "11:00", "evening": "15:00"}  # FDDB's boundaries; Frühstück starts at 00:00

# German labels for validation errors; FastAPI's default messages are English.
FIELD_LABELS = {
    "name": "Name", "ean": "EAN", "brand": "Marke", "quantity": "Füllmenge", "package_grams": "Packungsgewicht",
    "piece_grams": "Gewicht pro Stück", "kcal": "kcal", "protein": "Eiweiß", "carbs": "Kohlenhydrate", "fat": "Fett",
    "saturated_fat": "Gesättigte Fettsäuren", "sugar": "Zucker", "fiber": "Ballaststoffe", "salt": "Salz",
    "portions": "Portionen", "grams": "Gramm", "code": "BLS-Code", "source": "Quelle", "image_url": "Bild", "photo": "Foto",
    "images": "Bilder", "image": "Foto", "day": "Datum", "time": "Uhrzeit", "slot": "Mahlzeit", "product_id": "Produkt",
    "amount": "Menge", "unit": "Einheit", "portion": "Portion", "action": "Aktion", "ids": "Einträge",
    "new_ids": "Neue Einträge", "eid": "Eintrag", "height_cm": "Größe", "start_weight": "Startgewicht",
    "target_weight": "Zielgewicht", "goals": "Ziele", "noon_from": "Mittag ab", "evening_from": "Abend ab",
    "q": "Suche", "pid": "Produkt", "recipe_id": "Rezept", "rid": "Rezept", "servings": "Portionen",
    "total_grams": "Gesamtgewicht", "items": "Zutaten", "item": "Zutat", "all": "Alle", "persons": "Personen",
    "kind": "Art", "value": "Wert", "days": "Zeitraum", "from": "Von", "to": "Bis",
    "planner_recipe_id": "Rezept aus dem Essensplaner", "plan_id": "Planeintrag", "meal": "Mahlzeit",
    "thumbnail": "Bild", "products": "Produkte", "ref": "Produkt", "plans": "Planeinträge", "on": "Sensoren", "base": "Stand",
    "format": "Format", "version": "Version", "profile": "Profil", "favorites": "Favoriten", "recipes": "Rezepte",
    "recipe_favorites": "Lieblingsrezepte", "entries": "Einträge", "measurements": "Messwerte", "id": "Nummer",
    "product": "Produkt", "recipe": "Rezept", "shared_all": "Für alle", "shared_with": "Geteilt mit",
    "per_portion": "Pro Portion", "from_day": "Bisheriger Tag", "change": "Änderung", "fallback": "Werte vom Handy", "basis": "Nährwerte",
}

ClockTime = Annotated[str, StringConstraints(pattern=r"^([01]\d|2[0-3]):[0-5]\d$")]
Unit = Literal["g", "ml", "portion", "piece", "package"]
EntryId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{8,64}$")]
Slot = Literal[SLOTS]


# --- Profile and goals --------------------------------------------------------------------------

class GoalsIn(BaseModel):
    """Per day; None = no goal, and so is 0 (BUG-022: the same for every goal, on the phone, in sensors and report)."""
    kcal: float | None = Field(None, gt=0, le=20000)
    protein: float | None = Field(None, gt=0, le=2000)
    carbs: float | None = Field(None, gt=0, le=2000)
    fat: float | None = Field(None, gt=0, le=2000)

    @field_validator("kcal", "protein", "carbs", "fat", mode="before")
    @classmethod
    def zero_is_no_goal(cls, v):
        return None if isinstance(v, (int, float)) and not isinstance(v, bool) and v == 0 else v


class ProfileIn(BaseModel):
    height_cm: float | None = Field(None, ge=50, le=260)
    start_weight: float | None = Field(None, ge=20, le=400)
    target_weight: float | None = Field(None, ge=20, le=400)
    goals: GoalsIn = Field(default_factory=GoalsIn)
    noon_from: ClockTime = DEFAULT_SLOT_START["noon"]
    evening_from: ClockTime = DEFAULT_SLOT_START["evening"]


# --- Products -----------------------------------------------------------------------------------

class BlsPickIn(BaseModel):
    """A food picked from the Bundeslebensmittelschlüssel search (decision 0080), by its BLS code."""
    code: Annotated[str, StringConstraints(pattern=r"^[A-Z][0-9A-Z]{6}$")]


class OffPickIn(BaseModel):
    ean: str

    @field_validator("ean")
    @classmethod
    def check_ean(cls, v):
        v = "".join(v.split())
        if not products.valid_ean(v):
            raise ValueError("invalid EAN")
        return v


class ProductPhotosIn(BaseModel):
    images: list[Annotated[str, StringConstraints(max_length=4_000_000)]] = Field(min_length=1, max_length=2)


class BarcodePhotoIn(BaseModel):
    image: Annotated[str, StringConstraints(max_length=4_000_000)]


class EstimateIn(BaseModel):
    name: RequiredText


# --- Favourites and recent items ----------------------------------------------------------------

class SearchedIn(BaseModel):
    product_id: int


# --- Diary (decision 0038) ----------------------------------------------------------------------

class EntryIn(BaseModel):
    """A product amount (product_id, amount, unit, portion), an amount of an own recipe (recipe_id; unit
    portion "Portion" or g), portions of an Essensplaner recipe (planner_recipe_id) or a quick entry (name
    and kcal, no product). slot None: from the time and the person's slot times."""
    day: date
    time: ClockTime
    slot: Slot | None = None
    product_id: int | None = None
    recipe_id: int | None = None
    planner_recipe_id: int | None = None
    amount: float | None = Field(None, gt=0, le=100000)
    unit: Unit = "g"
    portion: Text | None = None
    name: Text | None = None
    kcal: float | None = Field(None, ge=0, le=20000)
    protein: float | None = Field(None, ge=0, le=2000)
    carbs: float | None = Field(None, ge=0, le=2000)
    fat: float | None = Field(None, ge=0, le=2000)
    # The entry's "updated" this change was made from (the app sends it, decision 0045): if the entry has
    # changed since, on another device, the change is refused instead of overwriting the newer one.
    base: str | None = Field(None, max_length=40)
    # The product's or recipe's values as the phone has them: used if it was deleted before the change
    # arrived (entered offline, BUG-017); the entry then keeps them without the product, like after a delete.
    fallback: EntryFallbackIn | None = None


class BulkIn(BaseModel):
    """move: to day and/or slot. copy: to day (and slot), as new entries with new_ids (made by the app,
    one per id). delete / restore: mark deleted or bring back."""
    action: Literal["move", "copy", "delete", "restore"]
    ids: list[EntryId] = Field(min_length=1, max_length=500)
    day: date | None = None
    slot: Slot | None = None
    new_ids: list[EntryId] | None = Field(None, max_length=500)


# --- Own recipes (decision 0039) ----------------------------------------------------------------

class QuickItemIn(BaseModel):
    """An item without product (decision 0075), e.g. "Prise Salz" or "1 EL Öl": its values as a whole."""
    name: RequiredText
    kcal: float = Field(ge=0, le=20000)
    protein: float | None = Field(None, ge=0, le=2000)
    carbs: float | None = Field(None, ge=0, le=2000)
    fat: float | None = Field(None, ge=0, le=2000)


class RecipeItemIn(BaseModel):
    """A product amount, or a quick item (quick, amount = how many of it). product_id and quick None: keep
    item number `item` of the saved recipe as it is (its product was deleted)."""
    product_id: int | None = None
    quick: QuickItemIn | None = None
    item: int | None = None
    amount: float = Field(gt=0, le=100000)
    unit: Unit = "g"
    portion: Text | None = None


class RecipeIn(BaseModel):
    name: RequiredText
    servings: float = Field(1, gt=0, le=100)
    total_grams: float | None = Field(None, gt=0, le=100000)
    items: list[RecipeItemIn] = Field(min_length=1, max_length=100)
    # The picture (decision 0075): photo a new one (base64 JPEG), drop_photo removes it; neither keeps it.
    photo: Annotated[str, StringConstraints(max_length=8_000_000)] | None = None
    drop_photo: bool = False


class SharingIn(BaseModel):
    """all: everyone in this installation; else the persons listed (empty: private)."""
    all: bool = False
    persons: list[Annotated[str, StringConstraints(max_length=200)]] = Field(default_factory=list, max_length=100)


# --- With the Essensplaner (decision 0042) --------------------------------------------------------

class EatenIn(BaseModel):
    """Portions of a planned meal (plan_id; None from the cooking mode), eaten by the HA user the
    Essensplaner forwards. recipe_id: the Essensplaner's recipe (None for a plan entry without recipe).
    Values per portion; kcal is needed."""
    plan_id: int | None = None
    recipe_id: int | None = None
    day: date
    meal: Literal["Frühstück", "Mittag", "Abend"] | None = None
    name: RequiredText
    thumbnail: Text | None = None
    portions: float = Field(1, gt=0, le=20)
    kcal: float = Field(ge=0, le=20000)
    protein: float | None = Field(None, ge=0, le=2000)
    carbs: float | None = Field(None, ge=0, le=2000)
    fat: float | None = Field(None, ge=0, le=2000)


class MovedProductIn(ProductIn):
    ref: int  # the product's id in the Essensplaner


class MoveIn(BaseModel):
    products: list[MovedProductIn] = Field(max_length=500)


# --- Sensors in Home Assistant (decision 0043) -----------------------------------------------------

class SensorsIn(BaseModel):
    on: bool


# --- Body measurements and Bericht (decision 0040) -------------------------------------------------

Kind = Literal["weight", "hip", "waist"]


class MeasurementIn(BaseModel):
    value: float = Field(gt=0, le=1000)
    from_day: date | None = None  # moved from this day: its value goes in the same transaction (BUG-015)
    change: str | None = Field(default=None, max_length=64)  # the phone's change id: a repeat answers the same was (BUG-045)


# --- Backup file (decision 0065) -------------------------------------------------------------------

BACKUP_FORMAT = "ernaehrungstagebuch"
Amount = Annotated[float, Field(ge=0, le=100000)]


class BasisPortionIn(BaseModel):
    name: RequiredText
    grams: float = Field(gt=0, le=100000)


class BasisIn(BaseModel):
    """The copy of values an entry or a recipe item keeps: per 100 g, or per portion (per_portion)."""
    kcal: Amount | None = None
    protein: Amount | None = None
    carbs: Amount | None = None
    fat: Amount | None = None
    saturated_fat: Amount | None = None
    sugar: Amount | None = None
    fiber: Amount | None = None
    salt: Amount | None = None
    portions: list[BasisPortionIn] = Field(default_factory=list, max_length=10)
    piece_grams: Amount | None = None
    package_grams: Amount | None = None
    per_portion: bool = False

    def stored(self):
        v = self.model_dump()
        if not v["per_portion"]:
            del v["per_portion"]
        return json.dumps(v, ensure_ascii=False)


class EntryFallbackIn(BaseModel):
    """EntryIn.fallback: name, brand and values of the product or recipe as the phone has them."""
    name: RequiredText
    brand: Text | None = None
    basis: BasisIn


EntryIn.model_rebuild()  # its fallback refers to EntryFallbackIn, defined here after BasisIn


class BackupProductIn(ProductIn):
    id: int  # its id in the file: entries, recipes and favourites refer to it


class BackupItemIn(BaseModel):
    product: int | None = None  # a product of the file; None: kept as it was saved
    name: RequiredText
    brand: Text | None = None
    amount: float = Field(gt=0, le=100000)
    unit: Unit
    portion: Text | None = None
    grams: Amount
    basis: BasisIn


class BackupRecipeIn(BaseModel):
    id: int
    name: RequiredText
    servings: float = Field(gt=0, le=100)
    total_grams: float | None = Field(None, gt=0, le=100000)
    shared_all: bool = False
    shared_with: list[Annotated[str, StringConstraints(max_length=200)]] = Field(default_factory=list, max_length=100)
    items: list[BackupItemIn] = Field(min_length=1, max_length=100)
    photo: Annotated[str, StringConstraints(max_length=8_000_000)] | None = None  # base64 JPEG (decision 0075)


class BackupEntryIn(BaseModel):
    id: EntryId
    day: date
    time: ClockTime
    slot: Slot
    product: int | None = None
    recipe: int | None = None  # an own recipe of the file
    planner_recipe_id: int | None = None  # the Essensplaner's recipe it came from
    plan_id: int | None = None  # the Essensplaner's plan entry it was recorded for ("Gegessen?", decision 0075)
    name: RequiredText
    brand: Text | None = None
    image: Annotated[str, StringConstraints(max_length=500)] | None = None
    amount: float | None = Field(None, gt=0, le=100000)
    unit: Unit | None = None
    portion: Text | None = None
    grams: Amount | None = None
    basis: BasisIn | None = None
    kcal: float | None = Field(None, ge=0, le=20000)
    protein: float | None = Field(None, ge=0, le=2000)
    carbs: float | None = Field(None, ge=0, le=2000)
    fat: float | None = Field(None, ge=0, le=2000)
    saturated_fat: float | None = Field(None, ge=0, le=2000)
    sugar: float | None = Field(None, ge=0, le=2000)
    fiber: float | None = Field(None, ge=0, le=2000)
    salt: float | None = Field(None, ge=0, le=2000)


class BackupMeasurementIn(BaseModel):
    kind: Kind
    day: date
    value: float = Field(gt=0, le=1000)


class BackupIn(BaseModel):
    """One person's diary, profile, measurements, own recipes and favourites, with all products."""
    format: Literal[BACKUP_FORMAT]
    version: int = Field(1, ge=1, le=1)
    profile: ProfileIn | None = None
    products: list[BackupProductIn] = Field(default_factory=list, max_length=20000)
    favorites: list[int] = Field(default_factory=list, max_length=20000)
    recipes: list[BackupRecipeIn] = Field(default_factory=list, max_length=5000)
    recipe_favorites: list[int] = Field(default_factory=list, max_length=5000)
    entries: list[BackupEntryIn] = Field(default_factory=list, max_length=200000)
    measurements: list[BackupMeasurementIn] = Field(default_factory=list, max_length=50000)
