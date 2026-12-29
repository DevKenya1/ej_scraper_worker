FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Throwaway key, set for this command only.
RUN DJANGO_SECRET_KEY=build-only-not-secret python manage.py collectstatic --noinput

EXPOSE 8000

# The headers stop the HTTPS redirect and the ALLOWED_HOSTS check from failing a local request.
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
  CMD python -c "import os, urllib.request as u; h = os.environ.get('ALLOWED_HOSTS', '').split(',')[0].strip().lstrip('.'); u.urlopen(u.Request('http://127.0.0.1:8000/api/health/', headers={'Host': h if h not in ('', '*') else 'localhost', 'X-Forwarded-Proto': 'https'}), timeout=4)"

CMD ["sh", "entrypoint.sh"]
