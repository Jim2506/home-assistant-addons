# 0037: Nutrition tracking as a separate add-on that owns the products

- **Status:** accepted
- **Date:** 2026-12-20
- **Supersedes:** "One add-on" in the first version of [nutrition-tracking.md](../nutrition-tracking.md)

## Context

- The household wants a food diary replacing FDDB: per HA user, private, with goals, week overview, body measurements and offline entry. Target picture: [nutrition-tracking.md](../nutrition-tracking.md).
- It should be usable on its own, also by other households installing from this public repository, and connected to the Essensplaner when both are installed.
- Home Assistant gives each add-on one sidebar panel. A tracker inside the Essensplaner would share its panel and couldn't be installed alone.
- Products (scanning, Open Food Facts, photo reading) were built into the Essensplaner in 0.24.0 ([0034](0034-products-and-ingredient-nutrition.md)). A diary needs them every day; the Essensplaner needs them for recipe nutrition.

## Decision

- **A second add-on**, "Ernährungstagebuch", in this repository: own slug, sidebar panel, version, database and changelog. Same stack and conventions as the Essensplaner (FastAPI, SQLite, ES modules, German UI, HA theme).
- **The tracker owns the products.**
  - When both are installed, the Essensplaner reads products from the tracker for ingredient links and recipe nutrition. Its existing products and links move to the tracker once.
  - Without the tracker, the Essensplaner keeps its own product page (0.24.0) unchanged.
  - Rejected: two catalogues with copying between them (scanning twice, keeping copies in sync).
- **Connection** over the add-ons' internal network, found through the Supervisor; both work fully alone.
- **Persons** are HA users (ingress user headers); diary, goals and measurements are private per person; products are shared within the installation.

## Consequences

- Two add-ons to version and release. Shared code (product scanning, Open Food Facts, photo reading) starts as a copy of the Essensplaner's and moves to the tracker; the Essensplaner keeps only what it needs when the tracker is absent.
- The connection needs a small API between the add-ons and a way to find each other; to be verified before phase 5 of the plan.
- Repository layout gains a second add-on folder; CLAUDE.md and the root README describe both.
