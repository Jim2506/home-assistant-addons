# Home Assistant's Python base image (Alpine, s6-overlay as init); build.yaml names it per architecture,
# the default is for a plain docker build (CI, local). Decision 0056.
ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base-python:3.14-alpine3.24
FROM ${BUILD_FROM}
ARG BUILD_ARCH=amd64
ARG BUILD_VERSION=dev
# Sent with every API answer, so an open page notices an update (review FE-10).
ENV ADDON_VERSION=${BUILD_VERSION}
LABEL io.hass.type="addon" io.hass.name="Ernährungstagebuch" io.hass.arch="${BUILD_ARCH}" io.hass.version="${BUILD_VERSION}"
ENV PIP_ROOT_USER_ACTION=ignore PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt .
# Every package pinned and hashed (decision 0047).
RUN pip install --no-cache-dir --require-hashes -r requirements.txt
COPY app ./app
# Run by s6-overlay's /init (the image's entrypoint), which stops it cleanly with the add-on. /init starts
# the CMD with an empty environment; with-contenv gives it the container's: SUPERVISOR_TOKEN, TZ,
# ADDON_VERSION (decision 0058).
CMD ["/command/with-contenv", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8100"]
