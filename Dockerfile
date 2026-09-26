# syntax=docker/dockerfile:1.7
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt ./
COPY --from=llm_client . /opt/llm_client
RUN sed '\|^llm-client @ |d' requirements.txt > /tmp/requirements-container.txt \
    && pip install --no-cache-dir -r /tmp/requirements-container.txt \
    && pip install --no-cache-dir /opt/llm_client

COPY . .

EXPOSE 8014

CMD ["python3", "scripts/run_public_demo.py", "--host", "0.0.0.0", "--port", "8014"]
