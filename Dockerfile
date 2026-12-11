FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv/omni
COPY pyproject.toml README.md requirements-api.lock.txt ./
COPY app app
COPY datasets datasets
COPY features features
COPY ml ml
COPY monitoring monitoring
COPY omnicompress omnicompress
RUN python -m pip install --no-cache-dir -r requirements-api.lock.txt \
    && useradd --create-home --uid 10001 omni \
    && chown -R omni:omni /srv/omni
USER omni
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=3)" || exit 1
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
