"""One key for ingredient and item names (decision 0063): stripped and casefolded, so "Äpfel" and
"äpfel", "Strauß" and "Strauss" are the same item everywhere (shopping list, pantry, check dialog,
products, the to-do sync). Python, not SQL: SQLite's lower() and NOCASE only know ASCII."""


def name_key(name):
    return (name or "").strip().casefold()
