FROM python:3.13-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY cairn ./cairn
RUN pip install --no-cache-dir .

COPY web ./web
COPY packs ./packs

ENV CAIRN_HOST=0.0.0.0 \
    CAIRN_PORT=8000 \
    CAIRN_PACKS_DIR=/app/packs \
    CAIRN_WEB_DIR=/app/web \
    CAIRN_DB=/data/cairn.db

VOLUME ["/data"]
EXPOSE 8000
CMD ["python", "-m", "cairn"]
