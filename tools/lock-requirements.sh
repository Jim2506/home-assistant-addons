#!/bin/sh
# Regenerates requirements.txt, requirements-dev.txt and requirements-ui.txt of both add-ons from their *.in files
# (decision 0047), inside the image's Python so markers and wheels match HA's build.
# Usage: tools/lock-requirements.sh [--upgrade]   (needs Docker; run from the repository root)
#   without --upgrade: keeps every pinned version that still fits the *.in files
#   --upgrade:         moves indirect dependencies to their newest compatible versions
set -eu
cd "$(dirname "$0")/.."
# The add-ons' base image (decision 0056), without its s6 init.
docker run --rm --entrypoint "" -v "$(pwd -W 2>/dev/null || pwd):/repo" -w /repo \
  ghcr.io/home-assistant/amd64-base-python:3.14-alpine3.24-2026.11.1 sh -euc '
  pip install --quiet --disable-pip-version-check --root-user-action=ignore pip-tools
  for addon in meal_planner nutrition_tracker; do
    cd /repo/$addon
    pip-compile --quiet --generate-hashes --allow-unsafe --strip-extras --no-emit-index-url '"${1:-}"' \
      -o requirements.txt requirements.in
    # The test tools: same pins, no hashes (pip would demand Windows-only packages such as colorama).
    pip-compile --quiet --allow-unsafe --strip-extras --no-emit-index-url '"${1:-}"' \
      -o requirements-dev.txt requirements-dev.in
    pip-compile --quiet --allow-unsafe --strip-extras --no-emit-index-url '"${1:-}"' \
      -o requirements-ui.txt requirements-ui.in
  done
'
