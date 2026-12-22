# Test plan: <Title>

Written before the implementation, from the acceptance criteria in [analysis.md](analysis.md). The tests are in the QA commit named in [request.md](request.md).

## Cases

| AC | Case | Kind | File | Test |
|---|---|---|---|---|
| AC-1 | <normal case> | API | `meal_planner/tests/test_api.py` | `test_…` |
| AC-1 | <edge or error case> | API | … | … |
| AC-2 | <user flow> | UI (`-m ui`) | `…/tests/test_ui.py` | `test_…` |

Kinds: API, logic (pure function), migration, UI (`-m ui`), JS (pure frontend function through the `js` fixture), manual.

## Existing tests changed

<None, or each test with the AC that changes its expectation.>

## Manual checks

<What only a real HA install, a phone or a real Claude call can show; the `.tests/` scenario file each one was added to.>

## Expected failures before the implementation

```
<short pytest summary: each new test and why it fails now>
```

Existing tests: <N passed>. UI tests: <run / not run (no browser)>. `ruff check .`: <clean>.
