# Home Assistant's Python base image (Alpine, s6-overlay as init); build.yaml names it per architecture,
# the default is for a plain docker build (CI, local). Decision 0056.
ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base-python:3.14-alpine3.24-2026.11.1
FROM ${BUILD_FROM}
ARG BUILD_ARCH=amd64
ARG BUILD_VERSION=dev
# Sent with every API answer, so an open page notices an update (review FE-10).
ENV ADDON_VERSION=${BUILD_VERSION}
LABEL io.hass.type="addon" io.hass.name="Essensplaner" io.hass.arch="${BUILD_ARCH}" io.hass.version="${BUILD_VERSION}"
ENV PIP_ROOT_USER_ACTION=ignore PIP_DISABLE_PIP_VERSION_CHECK=1
# The base image is pinned to a release (decision 0061), so Alpine's security fixes since then come in
# here. tempio (HA's Go templating tool for add-on scripts) is not used by this add-on; removed so its
# outdated Go libraries are not in the image (decision 0069).
RUN apk upgrade --no-cache && rm -f /usr/bin/tempio
WORKDIR /app
COPY requirements.txt .
# Every package pinned and hashed (decision 0047); yt-dlp unpinned on purpose and kept current at
# runtime (decisions 0021, 0024), so it is installed on its own, outside the hash check, and like
# the runtime update only in a release that is three days old, from PyPI alone (HA's wheel index has
# no upload times; decision 0063).
RUN pip install --no-cache-dir --require-hashes -r requirements.txt \
 && pip install --isolated --root-user-action=ignore --no-cache-dir --uploaded-prior-to=P3D yt-dlp
COPY app ./app
# Docker's health check replaces config.yaml's watchdog (decision 0059): with the add-on's watchdog
# switched on, the Supervisor restarts it when api/health stops answering.
HEALTHCHECK --interval=30s --timeout=10s --start-period=60s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8099/api/health', timeout=8)"
# Run by s6-overlay's /init (the image's entrypoint), which stops it cleanly with the add-on. /init starts
# the CMD with an empty environment; with-contenv gives it the container's: SUPERVISOR_TOKEN, TZ,
# ADDON_VERSION (decision 0058).
CMD ["/command/with-contenv", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8099"]
