FROM python:3.12-slim-bookworm AS builder
WORKDIR /build
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip wheel --no-cache-dir --wheel-dir /wheels ".[postgres]"

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1
WORKDIR /app
RUN groupadd --gid 10001 cyclone && useradd --uid 10001 --gid cyclone --create-home cyclone
COPY --from=builder /wheels /wheels
RUN python -m pip install --no-cache-dir --no-index --find-links=/wheels "cyclone-distribution[postgres]" && rm -rf /wheels
RUN mkdir -p /var/lib/cyclone/database /var/lib/cyclone/packages /var/lib/cyclone/temp && chown -R cyclone:cyclone /var/lib/cyclone
USER cyclone
EXPOSE 8081
CMD ["cyclone", "serve"]
