# Verification: <Title>

**Result: passed / failed** (YYYY-MM-DD, at `<sha>`)

## Acceptance criteria

| AC | Result | Tests | Code |
|---|---|---|---|
| AC-1 | met / partly met / not met | `test_…` (passes) | `path:line` |

## Tests since QA

<Unchanged, or each change and whether its reason holds.>

## Runs

```
meal_planner:       pytest -q        <summary line>
                    pytest -q -m ui  <summary line or "not run: no browser">
nutrition_tracker:  …
root:               ruff check .     <result>
                    python tools/sync_shared.py --check  <result>
```

## Release checklist

- [ ] `Changelog-Feature(…)` / `Changelog-Fix(…)` line in a commit for each changed add-on; `version` and `CHANGELOG.md` untouched
- [ ] Shared files edited in `shared/` and synced
- [ ] Migration step and test, `REFERENCES` (if the schema changed)
- [ ] German UI and error texts, `FIELD_LABELS`, translations
- [ ] Frontend conventions (relative URLs, theme colours, icons, no `confirm()`, `html` tag, `data-act`)
- [ ] Decision record linked in `.docs/README.md`, `architecture.md`, backlog, `DOCS.md`

## Beyond the criteria

<Anything the diff does that wasn't asked for; anything promised under "Where it fits" that the UI doesn't do; security notes.>

## To fix

<Only when failed: a numbered list of what has to change.>
