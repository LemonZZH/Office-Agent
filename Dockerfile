# Office-Agent Chatroom Studio — multi-stage image (React frontend + FastAPI backend
# + LibreOffice / Poppler / CJK fonts for real rendering and formula recalculation).

# ---------------------------------------------------------------------------
# Stage 1: build the React frontend -> /app/frontend/dist
# ---------------------------------------------------------------------------
FROM node:22-bookworm-slim AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# ---------------------------------------------------------------------------
# Stage 2: runtime (Python 3.12 + Node 22 + LibreOffice + Poppler + CJK fonts)
# ---------------------------------------------------------------------------
FROM python:3.12-slim-bookworm

# Node 22 is needed by the PPTX engine (pptxgenjs). Both base images are pinned to Debian
# bookworm (same glibc), so the official binary + npm tree can be copied across safely. Only
# node/npm are copied (NOT all of /usr/local, which would clobber Python).
COPY --from=frontend-builder /usr/local/bin/node /usr/local/bin/node
COPY --from=frontend-builder /usr/local/lib/node_modules /usr/local/lib/node_modules
RUN ln -sf /usr/local/lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm \
 && ln -sf /usr/local/lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx \
 && node -v && npm -v

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      libreoffice-impress libreoffice-writer libreoffice-calc \
      poppler-utils fonts-noto-cjk fontconfig curl ca-certificates \
 && rm -rf /var/lib/apt/lists/* \
 && fc-cache -f

ENV PYTHONUTF8=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    STUDIO_HOST=0.0.0.0 \
    STUDIO_PORT=8787

WORKDIR /app

# Dependency layers first for better build caching.
COPY package.json package-lock.json ./
RUN npm ci --omit=dev
COPY requirements.txt ./requirements.txt
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt -r backend/requirements.txt

# Application sources.
COPY .agents/ ./.agents/
COPY backend/ ./backend/
COPY tools/ ./tools/
COPY benchmarks/ ./benchmarks/
COPY docs/ ./docs/
COPY --from=frontend-builder /app/frontend/dist ./frontend/dist

# Runtime state (SQLite, custom templates, workspaces). Mount these as volumes.
RUN mkdir -p /app/memory /app/decks
VOLUME ["/app/memory", "/app/decks"]

EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python3 -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/api/health' % os.environ.get('STUDIO_PORT', '8787'), timeout=3)" || exit 1

CMD ["python3", "-m", "backend.main"]
