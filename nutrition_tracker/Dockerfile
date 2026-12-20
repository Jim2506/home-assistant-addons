FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
# Every package pinned and hashed (decision 0046).
RUN pip install --no-cache-dir --require-hashes -r requirements.txt
COPY app ./app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8100"]
