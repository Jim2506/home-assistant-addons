FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
# Every package pinned and hashed (decision 0047); yt-dlp unpinned on purpose and kept current at
# runtime (decisions 0021, 0024), so it is installed on its own, outside the hash check.
RUN pip install --no-cache-dir --require-hashes -r requirements.txt \
 && pip install --no-cache-dir yt-dlp
COPY app ./app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8099"]
