"""Suggestions for the ingredients page: names that are probably the same ingredient (decision 0023).

Only suggestions; the user merges them on the page. The rules aim at few false hits, since
German compounds are often different ingredients (Kartoffel / Kartoffelmehl):

- singular/plural and inflection: Zwiebel/Zwiebeln, Tomate/Tomaten, Karotte/Karotten;
- a name plus a variant word: "Schmelzkäse light", "Mehl (Type 405)";
- a name plus a portion word: Knoblauch/Knoblauchzehen, Zimt/Zimtstange, Thymian/Thymianzweige;
- small typos in longer names: Paprika/Paprikia;
- regional or common synonyms from SYNONYMS: Möhre/Karotte, Frühlingszwiebel/Lauchzwiebel.
"""
import difflib
import re

SUFFIXES = ("en", "er", "n", "e", "s")  # tried in this order, longest first
PORTION_WORDS = ("zehen", "zehe", "stangen", "stange", "zweige", "zweig", "blätter", "blatt", "scheiben", "scheibe",
                 "stücke", "stück")  # not "würfel": Brühwürfel isn't Brühe
# Names for the same thing in a store; only clear cases (Sahne and Schlagsahne are not always the same).
SYNONYMS = (
    ("Möhre", "Karotte", "Mohrrübe", "Gelbe Rübe"),
    ("Frühlingszwiebel", "Lauchzwiebel", "Schlotte"),
    ("Kartoffel", "Erdapfel"),
    ("Tomatenmark", "Tomatenpüree"),
    ("Aubergine", "Melanzani"),
    ("Zucchini", "Zucchino"),
    ("Hackfleisch", "Gehacktes", "Hack"),
    ("Pfifferling", "Eierschwammerl"),
    ("Quark", "Topfen"),
    ("Sahne", "Rahm"),
    ("Blumenkohl", "Karfiol"),
    ("Rote Bete", "Rote Beete", "Rote Rübe"),
    ("Brühe", "Bouillon"),
    ("Speisestärke", "Maisstärke", "Maizena"),
)
TYPO_MIN_LENGTH = 6
TYPO_RATIO = 0.9


def stem(name):
    """Lowercased, ß → ss, without a German plural/inflection ending (if a word of 3+ letters is left)."""
    s = name.casefold().replace("ß", "ss").strip()
    for suffix in SUFFIXES:
        if s.endswith(suffix) and len(s) - len(suffix) >= 3:
            return s[: -len(suffix)]
    return s


def base_name(name):
    """The first word, without anything in brackets: "Schmelzkäse light" → "schmelzkäse"."""
    words = re.sub(r"\(.*?\)", " ", name).split()
    return words[0].casefold() if words else ""


def without_portion(name):
    s = name.casefold().strip()
    for word in PORTION_WORDS:
        if s.endswith(word) and len(s) > len(word) + 2:
            return s[: -len(word)]
    return s


def synonym_group(name):
    """Index of the SYNONYMS group the name belongs to (plural and case ignored), or None."""
    return SYNONYM_STEMS.get(stem(name))


def same_ingredient(a, b):
    if a.casefold() == b.casefold():
        return False
    sa, sb = stem(a), stem(b)
    if sa == sb:
        return True
    if (group := synonym_group(a)) is not None and group == synonym_group(b):
        return True
    # variant word: one name is the other's first word plus more words
    several_words = " " in a.strip() or " " in b.strip() or "(" in a + b
    if several_words and stem(base_name(a)) == stem(base_name(b)) and (
            base_name(a) == a.casefold().strip() or base_name(b) == b.casefold().strip()):
        return True
    if stem(without_portion(a)) == stem(without_portion(b)) and (
            without_portion(a) != a.casefold().strip() or without_portion(b) != b.casefold().strip()):
        return True
    shorter = min(len(sa), len(sb))
    return shorter >= TYPO_MIN_LENGTH and difflib.SequenceMatcher(None, sa, sb).ratio() >= TYPO_RATIO


SYNONYM_STEMS = {stem(n): g for g, names in enumerate(SYNONYMS) for n in names}


def suggestions(ingredients):
    """ingredients: [{name, recipes}] (one per name, as GET api/ingredients returns them).
    Returns groups [{names, target}]: names most used first, target = the most used name
    (shorter on a tie); groups with the most recipes first."""
    names = [i["name"] for i in ingredients]
    count = {i["name"]: i["recipes"] for i in ingredients}
    parent = {n: n for n in names}

    def root(n):
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    for i, a in enumerate(names):
        for b in names[i + 1:]:
            if same_ingredient(a, b):
                parent[root(a)] = root(b)
    groups = {}
    for n in names:
        groups.setdefault(root(n), []).append(n)
    result = []
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort(key=lambda n: (-count[n], len(n), n.casefold()))
        result.append({"names": members, "target": members[0]})
    result.sort(key=lambda g: (-sum(count[n] for n in g["names"]), g["target"].casefold()))
    return result
