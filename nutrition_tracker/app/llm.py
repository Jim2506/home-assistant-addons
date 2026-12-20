"""Claude calls: reading package photos and barcodes, estimating generic foods.

Prompts and tool schemas are German on purpose: they steer German output (decision 0002).
Reading photos started as a copy of the Essensplaner's importer (decision 0034).
"""
import os

from . import products

MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5")
LLM_TIMEOUT_S = 180  # a hanging request must not hold a worker thread for the SDK's default of ten minutes


def available():
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


def call_tool(system, tool, content, missing):
    """One request that should end in one call of tool; returns its input."""
    if not available():
        raise RuntimeError("Kein Anthropic-API-Key in der Add-on-Konfiguration eingetragen")
    import anthropic
    msg = anthropic.Anthropic(timeout=LLM_TIMEOUT_S).messages.create(
        model=MODEL,
        max_tokens=16000,  # room for thinking, which newer models do by default
        system=system,
        tools=[tool],
        # Forcing the tool ({"type": "tool"}) is rejected by models that think; the prompt asks for the call instead.
        tool_choice={"type": "auto", "disable_parallel_tool_use": True},
        messages=[{"role": "user", "content": content}],
    )
    if msg.stop_reason == "max_tokens":
        raise RuntimeError("Antwort des Modells abgeschnitten")
    block = next((b for b in msg.content if b.type == "tool_use"), None)
    if block is None:
        text = " ".join(getattr(b, "text", "") for b in msg.content if b.type == "text").strip()
        raise RuntimeError(missing + (f": {text[:200]}" if text else ""))
    return block.input


NUTRIENT_PROPS = {k: {"type": ["number", "null"], "description": d} for k, d in (
    ("kcal", "kcal pro 100 g"), ("protein", "Eiweiß g/100 g"), ("carbs", "Kohlenhydrate g/100 g"),
    ("fat", "Fett g/100 g"), ("saturated_fat", "davon gesättigte Fettsäuren g/100 g"), ("sugar", "davon Zucker g/100 g"),
    ("fiber", "Ballaststoffe g/100 g"), ("salt", "Salz g/100 g"))}

PRODUCT_TOOL = {
    "name": "save_product",
    "description": "Speichert das Produkt von den Fotos. Immer genau einmal aufrufen.",
    "input_schema": {"type": "object", "required": ["found", "name", *NUTRIENT_PROPS], "properties": {
        "found": {"type": "boolean", "description": "true, wenn eine Nährwerttabelle oder Verpackung zu erkennen ist."},
        "name": {"type": "string", "description": "Produktname auf Deutsch, ohne Marke, z. B. 'Frischkäse light'."},
        "brand": {"type": ["string", "null"]},
        "quantity": {"type": ["string", "null"], "description": "Füllmenge wie aufgedruckt, z. B. '200 g'."},
        "package_grams": {"type": ["number", "null"], "description": "Füllmenge in g bzw. ml."},
        **NUTRIENT_PROPS,
    }},
}
PRODUCT_SYSTEM = """Du liest Lebensmittelverpackungen: Vorderseite (Name, Marke, Füllmenge) und Nährwerttabelle.
Antworte ausschließlich mit genau einem Aufruf des Werkzeugs save_product, ohne weiteren Text.
Regeln:
- Nährwerte immer pro 100 g bzw. 100 ml. Steht nur ein Wert pro Portion da, rechne mit der Portionsgröße um.
- Energie in kcal; steht nur kJ da, teile durch 4,184.
- Erfinde nichts: was nicht zu lesen ist, ist null."""


def read_product(images):
    """Photos (base64 JPEG) of the front and the nutrition table -> product draft fields (not checked yet)."""
    content = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": d}} for d in images]
    content.append({"type": "text", "text": "Fotos eines Produkts: Vorderseite und/oder Nährwerttabelle."})
    return call_tool(PRODUCT_SYSTEM, PRODUCT_TOOL, content, "Modell hat kein Produkt geliefert")


BARCODE_TOOL = {
    "name": "save_barcode",
    "description": "Speichert die Ziffern des Strichcodes. Immer genau einmal aufrufen.",
    "input_schema": {"type": "object", "required": ["code"], "properties": {
        "code": {"type": ["string", "null"], "description": "Nur die Ziffern unter dem Strichcode, ohne Leerzeichen; null, wenn nicht lesbar."}}},
}


def read_barcode(image):
    """Photo of a barcode -> its digits as printed below it, or None (fallback where the browser can't decode)."""
    answer = call_tool("Du liest die Ziffern unter einem EAN-Strichcode ab. Antworte nur mit einem Aufruf von save_barcode.",
                       BARCODE_TOOL, [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": image}},
                                      {"type": "text", "text": "Welche Ziffern stehen unter dem Strichcode?"}],
                       "Modell hat keinen Strichcode geliefert")
    code = "".join(c for c in str(answer.get("code") or "") if c.isdigit())
    return code or None


FOOD_TOOL = {
    "name": "save_food",
    "description": "Speichert typische Nährwerte eines allgemeinen Lebensmittels. Immer genau einmal aufrufen.",
    "input_schema": {"type": "object", "required": ["known", "name", *NUTRIENT_PROPS, "portions"], "properties": {
        "known": {"type": "boolean", "description": "false, wenn es kein Lebensmittel ist oder zu unklar zum Schätzen."},
        "name": {"type": "string", "description": "Üblicher deutscher Name mit Zubereitung, z. B. 'Kartoffeln, gekocht'."},
        **NUTRIENT_PROPS,
        "piece_grams": {"type": ["number", "null"], "description": "Gewicht eines Stücks in g, falls man es stückweise isst (Ei, Apfel), sonst null."},
        "portions": {"type": "array", "description": "Bis zu drei übliche Portionsgrößen, z. B. 'Esslöffel' = 15 g, 'Scheibe' = 40 g.",
                     "items": {"type": "object", "required": ["name", "grams"],
                               "properties": {"name": {"type": "string"}, "grams": {"type": "number"}}}},
    }},
}
FOOD_SYSTEM = """Du gibst für ein allgemeines Lebensmittel ohne Marke typische Nährwerte pro 100 g an, wie sie deutsche Nährwerttabellen (z. B. Bundeslebensmittelschlüssel) nennen.
Antworte ausschließlich mit genau einem Aufruf des Werkzeugs save_food, ohne weiteren Text.
Regeln:
- Ist die Zubereitung nicht genannt, nimm die übliche Form, in der man es isst (Kartoffeln gekocht, Reis gekocht, Apfel roh) und nenne sie im Namen.
- Unbekanntes ist null. Erfinde keine Marke."""


def estimate_food(name):
    """A generic food ("Kartoffeln") -> typical values per 100 g, piece weight and portions (not checked yet)."""
    return call_tool(FOOD_SYSTEM, FOOD_TOOL, [{"type": "text", "text": f"Lebensmittel: {name}"}],
                     "Modell hat keine Werte geliefert")


def food_draft(answer):
    """The model's answer about a generic food -> a product draft, or None if it couldn't estimate it."""
    name = str(answer.get("name") or "").strip()[:200]
    if not answer.get("known") or not name:
        return None
    portions = []
    for p in answer.get("portions") or []:
        grams = products.number(p.get("grams") if isinstance(p, dict) else None, 10000)
        label = str(p.get("name") or "").strip()[:200] if isinstance(p, dict) else ""
        if grams and label:
            portions.append({"name": label, "grams": grams})
    return {"ean": None, "name": name, "brand": None, "quantity": None, "package_grams": None,
            "piece_grams": products.number(answer.get("piece_grams"), 10000) or None, "portions": portions[:3],
            "image_url": None, "source": "estimate", **products.nutrients_of(answer)}
