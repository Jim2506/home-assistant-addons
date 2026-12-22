# BUG-026 — Recipe search doesn't match „kase“ to „Käsespätzle“ (umlauts not folded)

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** not a bug? (no search in the tracker folds umlauts, product search neither; the UI doesn't even use the server's recipe search. A feature request for umlaut-insensitive search everywhere.)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-REC-021 (in .tests/ernaehrungstagebuch/06-recipes.md)

## What happens
Searching recipes for „kase“ finds nothing, while „SPÄTZLE“ finds „Käsespätzle“ (case is folded, umlauts are not).

## Steps to reproduce
1. Own recipe „Käsespätzle“.
2. Rezepte → search „kase“ → „Kein Rezept gefunden.“

## Expected
Depends on the decision: if search should forgive missing umlauts, „kase“ (and „kaese“) find „Käse…“ in recipes, products and the BLS alike.

## Cause
- `nutrition_tracker/app/routes/recipes.py:26-29` — `words = [w.casefold() …]; … all(w in r["name"].casefold() for w in words)`. This `?q=` is not called by the app.
- What the user actually uses is client-side: `static/js/views/recipes.js:39-49` (`r.name.toLowerCase().includes(q)`) and in Hinzufügen `static/js/views/add.js:115` → `store.js:484-485` (`searchCopy`, lowercase + plural forms).
- Product search does the same: `routes/products.py:31-36` (`casefold()` + `word_in`, the comment only says SQLite doesn't fold Ä/Ö/Ü case), `catalog.py:29-30`; BLS `bls.py:57-62`. Nothing folds „ä“ to „a“. The only difference: recipe search lacks the plural forms (`word_forms`) product search has.

So recipes behave like products; the reported asymmetry doesn't exist.

## Fix idea
If wanted, a decision for one search key: `casefold()`, then ä→a (and „ae“→a), ö→o, ü→u, ß→ss, used by `catalog.word_in`, `bls.search`, `routes/recipes.py` and the client `searchCopy`/filters (a `searchKey()` in `format.js`, mirrored in Python). Tests in `nutrition_tracker/tests/test_products.py`, `test_recipes.py`, and table-driven in `test_ui.py`. Minor version bump (new behaviour) of the Ernährungstagebuch with a CHANGELOG entry; the Essensplaner's `names.name_key` (decision 0063) should be considered for the same rule.
