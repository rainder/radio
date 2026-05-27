# syntax=docker/dockerfile:1.7
#
# Minimal radio web UI. Flask + python-mpd2 + requests, served by gunicorn.
# Talks to MPD over the docker network and to Radio Browser over the internet.

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        tini \
        ca-certificates \
        curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app.py .
COPY popularity.py .
COPY static/ ./static/

# Favorites live here; the compose file mounts a host directory over the top
# so they survive container rebuilds.
RUN mkdir -p /data && chmod 0777 /data

EXPOSE 8080

ENTRYPOINT ["tini", "--"]
# Single worker, generous thread pool. The destinations registry is in
# in-process memory so multiple worker processes would silo state. Threads
# matter because /api/logo blocks on external HTTP -- without enough slack
# a page that renders ~50 cards can saturate the pool and make /api/status
# or /api/destinations time out.
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "1", "--threads", "32", "--timeout", "30", "--access-logfile", "-", "--error-logfile", "-", "app:app"]
