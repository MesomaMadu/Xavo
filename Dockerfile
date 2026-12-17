FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src ./src

# Installs native Bittensor v11 (including prebuilt manylinux bittensor-core wheel).
RUN pip install --upgrade pip && pip install ".[chain]"

RUN useradd --create-home --shell /bin/bash xavo && \
    mkdir -p /app/data && chown -R xavo:xavo /app
USER xavo

EXPOSE 8000 8091

CMD ["xavo-api"]
