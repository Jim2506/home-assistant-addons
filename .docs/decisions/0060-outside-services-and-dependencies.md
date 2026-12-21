# 0060: Retired Claude models, the real SDK in tests, deprecations as errors, Open Food Facts limits

- **Status:** accepted
- **Date:** 2026-12-21
- **Context of:** [0051](0051-claude-call-log-and-simple-model.md) and [0052](0052-effort-no-thinking.md) (models per purpose), [0034](0034-products-and-ingredient-nutrition.md) (Open Food Facts), [0047](0047-locked-dependencies.md) (locked dependencies); review findings DEP-6, DEP-4, DEP-5, NT-9, TEST-2

## Context

The review found that changes outside the repository only showed up at runtime:

- **A retired model** in the `model` option made every import fail with "model not found". The option held a fixed default, so an installation kept an old model after add-on updates that moved the default on.
- **The tests faked the Anthropic SDK** as a whole. A new SDK version that builds requests or raises errors differently would pass CI and break in HA.
- **Deprecation warnings** were printed but didn't fail, so a deprecated call went unnoticed until the API was removed.
- **Open Food Facts** allows 100 product reads and 10 searches a minute per client. Only the tracker's UI held back; the server asked on every request, a product scanned twice was asked twice, and the User-Agent didn't say where to reach us, as Open Food Facts asks.
- **The Instagram methods** (yt-dlp, instaloader) had no tests.

## Decision

- **Models** (`claude.py`, shared):
  - `model` is optional and empty by default. Empty, or a value that was once the add-on's default (`PAST_DEFAULTS`), means the current `DEFAULT_MODEL`, so updates move it on. The same applies to `model_simple`; empty still means the main model (0051).
  - `claude.create()` sends the request. If the API answers 404 for a model that isn't the default, the call is repeated once with the default for its kind. A warning is logged, and the model stays replaced until the add-on restarts.
  - `models()["replaced"]` lists the replacement, and KI-Nutzung shows it with a request to change the option. If the default itself is unknown, the German error stays.
- **The real SDK in tests** (`tests/test_claude.py`, shared): besides the fakes, tests send through `anthropic.Anthropic` with an `httpx2.MockTransport` that answers like the API (a recorded tool call, the API's error bodies, a timeout, a connection error). They check the request we build, the parsing of the answer, the token log, the retired-model retry and the German errors.
- **Deprecations** (`pytest.ini`, both add-ons): `DeprecationWarning` and `PendingDeprecationWarning` fail the tests. A warning from a third-party package we can't fix gets a narrow `ignore` line for that package.
- **Open Food Facts** (`off.py`, shared):
  - Answers (found, not found, search results) are kept for 15 minutes, at most 500. A search is keyed by its words, case ignored. Errors are not kept.
  - The add-on asks at most 100 product reads and 10 searches a minute. Beyond that, `off.Busy` gives a German message with the wait, and the routes answer 429.
  - The User-Agent names the repository URL.
- **yt-dlp and instaloader** (`tests/test_importer.py`):
  - yt-dlp: tested through a faked `subprocess.run` with yt-dlp's JSON. Our command line is parsed by the installed yt-dlp's own option parser, so a renamed option fails.
  - instaloader: the real package runs against a transport that answers with Instagram's login wall. It makes one request, doesn't retry, and the import goes on with the next method. A test checks that the constructor arguments and `Post` properties we use still exist.

## Consequences

- An installation that kept the old default (`claude-sonnet-5-5` or empty) follows the add-on's default from now on. A model typed in on purpose stays.
- An SDK update that changes the wire format, parsing or error classes fails CI before it reaches HA.
- A deprecation in a dependency can fail the tests after a lock-file update. It then gets a targeted ignore, or a fix in our code.
- In the tracker, a user who searches a lot sees the German wait message instead of Open Food Facts' refusal. Both add-ons keep their own counts; they share one IP address, so together they may still exceed the limits in rare cases.
- No positive instaloader test at the transport: that would rebuild Instagram's page format and break on every instaloader release. A wrong field is caught by the property check, a changed request by the login-wall test.
