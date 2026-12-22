# BUG-025 — Some product routes don't use the `Person` dependency, so they skip the "no HA user" check

- **Add-on:** Ernährungstagebuch
- **Severity:** low
- **Status:** open (confirmed in code, partly: `PUT api/products/{pid}` does use `Person`; defence in depth only, no data of a person is exposed)
- **Found:** 2026-12-22, while writing the manual test cases
- **Test cases:** NT-PER-006 (in .tests/ernaehrungstagebuch/01-persons-and-privacy.md)

## What happens
Inside HA, a request without the ingress user headers gets 403 „Ohne angemeldeten Home-Assistant-Benutzer gibt es kein Tagebuch. Bitte neu laden.“ (decision 0081, BE-4). That check lives in the `Person` dependency, and a few routes don't use it: `GET api/products/off`, `GET api/products/bls` and `DELETE api/products/{pid}`. A request through the ingress address without user headers can still search Open Food Facts / the BLS and delete a shared product (for everyone). Only the ingress guard (`only_ingress`, decision 0044) protects them. The products are shared by design, so no person's private data leaks; the gap is that a header-less request isn't refused consistently and the deletion can't be attributed.

Other routes without `Person` (for completeness): `GET api/planner/recipes`, `GET api/planner/recipes/{rid}` (`routes/planner.py`), `GET api/claude/usage` (shared `routes/usage.py`), `GET api/health` (intended), and `api/link/products/import` (intended: the Essensplaner's own call, decision 0081).

## Steps to reproduce
1. Run with `SUPERVISOR_TOKEN` set (or in HA), request from the ingress address without `X-Remote-User-Id`.
2. `DELETE api/products/<id>` → 200 (product deleted); `GET api/diary?day=…` → 403.

## Expected
Every browser-facing route refuses a header-less request inside HA with 403, as decision 0081 states („Inside HA, a request without user headers gets 403“).

## Cause
`nutrition_tracker/app/routes/products.py`:
- `:60-61` `def search_off(text: …, auto: bool = False):`
- `:94-95` `def search_bls(text: …):`
- `:174-175` `def delete_product(pid: int):`

The check is in `nutrition_tracker/app/persons.py:26-31` and only runs when `Person` is a parameter. (`PUT api/products/{pid}`, `products.py:163-164`, has `me: Person`, so the reported PUT is fine.)

## Fix idea
- Add `me: Person` (or `dependencies=[Depends(person)]`) to these routes; for a cleaner guarantee, add `Depends(person)` to the router of every browser-facing module except `health` and `api/link/...`, or a test that walks `app.routes` and asserts each `/api/` route (except an allow-list) depends on `person`.
- Tests: `nutrition_tracker/tests/test_security.py` — with `SUPERVISOR_TOKEN` set and no headers, these routes answer 403; plus the route-walk test.
- Release: patch bump of the Ernährungstagebuch with a CHANGELOG entry. If `routes/usage.py` is changed, it is a shared file: edit `shared/`, sync, bump both add-ons.
