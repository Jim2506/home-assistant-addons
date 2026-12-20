# 0047: Lock all Python dependencies with hashes; weekly vulnerability audit

- **Status:** accepted
- **Date:** 2026-12-20
- **Supersedes:** the last point of [0024](0024-pinned-dependencies.md) ("Transitive dependencies are not locked"); the rest of 0024 stays (direct pins, yt-dlp unpinned, Dependabot)

## Context

0024 pinned only the direct dependencies. The review of 2026-12-20 found what that leaves open:

- **Indirect packages float:** `starlette`, `pydantic`, `h11`, `lxml` and about 30 more were resolved anew on every image build in HA. Two installations of the same add-on version could run different versions, none of them the ones CI tested.
- **Nobody sees vulnerabilities in them:** GitHub's dependency graph reads `requirements.txt` as written, so packages not listed there never get a Dependabot alert.
- **Nothing checks regularly:** a new advisory for a pinned version shows up only if Dependabot alerts are switched on, and nothing fails visibly.

0024 had held back a lock file because it must be generated for the image's platform. Docker solves that.

## Decision

- **Inputs and lock files per add-on:**
  - `requirements.in` holds the direct dependencies, pinned as before.
  - `requirements.txt` is generated from it by `pip-compile --generate-hashes --allow-unsafe` and pins every package with all its hashes.
  - `requirements-dev.in` adds the test tools, with `-c requirements.txt` so shared packages keep the image's versions.
  - `requirements-dev.txt` is generated the same way, but **without hashes**. pip-compile runs on Linux and leaves out packages that only Windows needs (colorama for pytest and click), and pip's hash mode would refuse to install without them. The pins are still the image's.
- **Generated in the image's Python:** `tools/lock-requirements.sh` runs pip-compile in `python:3.12-slim` through Docker, so markers and wheels match HA's build (Linux, Python 3.12). The lock files have no platform-specific lines. The images were test-built for amd64 and aarch64.
- **The image checks hashes:** the Dockerfile installs with `pip install --require-hashes -r requirements.txt`. A changed or swapped package fails the build instead of being installed.
- **yt-dlp stays outside the lock** (0021, 0024). It goes in its own unpinned `pip install yt-dlp` line in the Essensplaner's Dockerfile, and the add-on still updates it at runtime. It has no required dependencies, so it adds nothing unlocked.
- **Dependabot** keeps reading the pip directories. It recognises pip-compile files, changes the pins in the `*.in` files and regenerates the lock files in the same pull request. The yt-dlp ignore rule is gone, since yt-dlp is no longer in any requirements file.
- **A test** (`tests/test_addon.py`) fails when a lock file no longer matches its input, when the test tools would run other versions than the image, or when the image would install unhashed packages.
- **Weekly audit** (`.github/workflows/audit.yml`), every Monday, on changes to a requirements file, and by hand:
  - `pip-audit` checks both lock files of both add-ons and the newest yt-dlp release against the PyPI/OSV advisory data.
  - A failed scheduled run sends GitHub's failure notification.
  - pip-audit itself is pinned. Its advisory data is fetched fresh on every run, so an older pip-audit still sees new advisories.

## Consequences

- Image builds are reproducible down to the last package. An update of any package is a reviewed pull request that the tests ran on, and it reaches HA with a version bump.
- Changing a pin by hand means editing the `*.in` file and running `tools/lock-requirements.sh` (needs Docker). The test points there if this is forgotten.
- Lock files are long, and Dependabot pull requests touch more lines.
- Dependabot alerts and security updates still have to be switched on in the repository settings (Settings → Code security). The weekly audit works without them.
- The base image (`python:3.12-slim`) and its Debian packages are not covered: that is a separate item (Dependabot for Docker, a pinned tag).
