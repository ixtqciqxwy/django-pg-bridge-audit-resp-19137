FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.lock /app/requirements.lock
RUN pip install --no-cache-dir -r /app/requirements.lock

COPY workspace/ /app/
RUN python -B manage.py collectstatic --noinput

EXPOSE 8000
HEALTHCHECK --interval=3s --timeout=3s --retries=20 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz/', timeout=2)"
CMD ["sh", "-c", "python -B manage.py collectstatic --noinput && for attempt in $(seq 1 30); do python -B manage.py migrate --noinput && python -B seed_bridges.py && break; echo waiting for database; sleep 2; done && python -B manage.py migrate --noinput && python -B seed_bridges.py && gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 2"]
