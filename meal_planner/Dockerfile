# Home Assistant's Python base image (Alpine, s6-overlay as init); build.yaml names it per architecture,
# the default is for a plain docker build (CI, local). Decision 0056.
ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base-python:3.14-alpine3.24
FROM ${BUILD_FROM}
ARG BUILD_ARCH=amd64
ARG BUILD_VERSION=dev
LABEL io.hass.type="addon" io.hass.name="Essensplaner" io.hass.arch="${BUILD_ARCH}" io.hass.version="${BUILD_VERSION}"
ENV PIP_ROOT_USER_ACTION=ignore PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements.txt .
# Every package pinned and hashed (decision 0047); yt-dlp unpinned on purpose and kept current at
# runtime (decisions 0021, 0024), so it is installed on its own, outside the hash check.
RUN pip install --no-cache-dir --require-hashes -r requirements.txt \
 && pip install --no-cache-dir yt-dlp
COPY app ./app
# Run by s6-overlay's /init (the image's entrypoint), which stops it cleanly with the add-on.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8099"]
