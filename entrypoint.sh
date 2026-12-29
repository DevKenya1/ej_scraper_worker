#!/bin/sh
set -e
python manage.py migrate --noinput
python manage.py run_scheduler &
exec gunicorn config.wsgi --bind 0.0.0.0:${PORT:-8000} --workers 2 --timeout 60
