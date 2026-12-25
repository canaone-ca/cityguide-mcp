FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY cityguide_mcp ./cityguide_mcp
COPY examples ./examples
COPY scripts ./scripts

# Point CITYGUIDE_CONFIG at your own config (mount it as a volume) to serve your city.
# The index lives inside the container, so a mounted folder can stay read-only.
ENV CITYGUIDE_CONFIG=/app/examples/canada-one/config.toml \
    CITYGUIDE_INDEX=/app/index/index.sqlite \
    CITYGUIDE_HOST=0.0.0.0 \
    CITYGUIDE_PORT=8000 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home --uid 10001 guide && chown -R guide /app
USER guide
EXPOSE 8000

# The server builds the index from the content when it starts.
CMD ["python", "-m", "cityguide_mcp.server"]
