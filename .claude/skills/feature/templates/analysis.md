# Analysis: <Title>

## Need

<What problem, for whom (household or one person), how often. What already covers it, fully or partly. Earlier decisions or backlog entries on it.>

## Where it fits

<Which add-on(s); the screens and flows it lives in; the existing patterns and shared parts it reuses; how it reads next to what is already there; what the other add-on does that is similar and must look the same. A short sketch of the UI with German labels as they would appear.>

## Architecture

<Routes, services, schema, frontend modules, shared files (in `shared/`), the link between the add-ons, HA integration, Claude calls and cost. `path:line` for every place that changes.>

### Data and upgrade

<New tables/columns and the migration step, `REFERENCES`, backup and restore, what existing installs see after the update.>

## Options considered

1. **<Chosen>**: <why>.
2. **<Alternative>**: <why not>.

Left out on purpose: <…>

## Acceptance criteria

- **AC-1** <observable, testable behaviour>
- **AC-2** <…>

## Release

- <Add-on>: <current version> → <new version> (minor/patch); shared files changed: <yes/no>.
- Docs: decision record, `architecture.md` <yes/no>, `DOCS.md` <yes/no>, backlog item <which>.

## Risks

<Security, data loss, cost, performance; what mitigates each.>

## Open questions

1. <Question>. Proposed default: <…>.

## Recommendation

**go / park / reject**: <one paragraph>.
