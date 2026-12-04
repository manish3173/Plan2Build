# API — container image.
#
# Works on Render, Fly.io, Railway or any Docker host. Build from the
# repository root:
#
#   docker build -f backend/Dockerfile -t plan2build-api .
#   docker run -p 8000:8000 plan2build-api
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# OpenCV and Shapely need a few shared libraries at runtime. The -headless
# OpenCV build avoids the X11/GL stack, but still links glib and libgomp.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libglib2.0-0 \
        libgomp1 \
        tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend backend

# Render/Fly inject PORT; default to 8000 for local docker run.
ENV PORT=8000
EXPOSE 8000

CMD ["sh", "-c", "uvicorn backend.app.main:app --host 0.0.0.0 --port ${PORT}"]
