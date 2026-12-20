#!/bin/sh
# Regenerates requirements.txt and requirements-dev.txt of both add-ons from their *.in files
# (decision 0047), inside the image's Python so markers and wheels match HA's build.
# Usage: tools/lock-requirements.sh [--upgrade]   (needs Docker; run from the repository root)
#   without --upgrade: keeps every pinned version that still fits the *.in files
#   --upgrade:         moves indirect dependencies to their newest compatible versions
set -eu
cd "$(dirname "$0")/.."
docker run --rm -v "$(pwd -W 2>/dev/null || pwd):/repo" -w /repo python:3.12-slim sh -euc '
  pip install --quiet --disable-pip-version-check pip-tools
  for addon in meal_planner nutrition_tracker; do
    cd /repo/$addon
    pip-compile --quiet --generate-hashes --allow-unsafe --strip-extras --no-emit-index-url '"${1:-}"' \
      -o requirements.txt requirements.in
    # The test tools: same pins, no hashes (pip would demand Windows-only packages such as colorama).
    pip-compile --quiet --allow-unsafe --strip-extras --no-emit-index-url '"${1:-}"' \
      -o requirements-dev.txt requirements-dev.in
  done
'
