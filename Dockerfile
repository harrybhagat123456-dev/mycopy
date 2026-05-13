# ═══════════════════════════════════════════════════════════════════
#  VJ-LinkProtector Bot — Production Dockerfile
#  Multi-stage build: builder → slim runtime
#  Works on Render, Railway, Fly.io, or any Docker host
# ═══════════════════════════════════════════════════════════════════

# ── Stage 1: Builder ──────────────────────────────────────────────
FROM python:3.10.13-slim-buster AS builder

# Install build dependencies (git for pip, gcc for tgcrypto)
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    gcc \
    g++ \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /build

# Install Python dependencies into a clean prefix
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ── Stage 2: Runtime ──────────────────────────────────────────────
FROM python:3.10.13-slim-buster

LABEL maintainer="VJ-LinkProtector"
LABEL description="All-in-one Telegram File Store + Link Protector Bot"

# Install only runtime system deps (no gcc/git needed at runtime)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -r botuser \
    && useradd -r -g botuser -d /app botuser

WORKDIR /app

# Copy installed Python packages from builder
COPY --from=builder /install /usr/local

# Copy application code
COPY . /app

# Create data directory for SQLite DB (persistent volume)
RUN mkdir -p /app/data && chown -R botuser:botuser /app

# Switch to non-root user for security
USER botuser

# Expose the web server port (Render injects PORT env var)
EXPOSE 8080

# Health check — hits the aiohttp /health endpoint
HEALTHCHECK --interval=30s --timeout=10s --start-period=15s --retries=3 \
    CMD curl -f http://localhost:${PORT:-8080}/health || exit 1

# Start the bot
CMD ["python", "main.py"]
