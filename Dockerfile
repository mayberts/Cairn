FROM python:3.13-slim

LABEL org.opencontainers.image.source="https://github.com/mayberts/Cairn" \
      org.opencontainers.image.description="Cairn: self-hosted game progress and collectibles tracker"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app
COPY pyproject.toml README.md ./
COPY cairn ./cairn
RUN pip install --no-cache-dir .

COPY web ./web
# Packs bundled with this image. They are copied into /data/packs on first
# start; packs already there (including your edits) are left alone.
COPY packs ./packs-default
# Importers and helpers, so they run inside the container:
#   docker exec cairn python tools/add_rdomap_styles.py /data/packs
COPY tools ./tools

ENV CAIRN_HOST=0.0.0.0 \
    CAIRN_PORT=8000 \
    CAIRN_WEB_DIR=/app/web \
    CAIRN_SEED_PACKS_DIR=/app/packs-default \
    CAIRN_PACKS_DIR=/data/packs \
    CAIRN_DB=/data/cairn.db

VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"
CMD ["python", "-m", "cairn"]
