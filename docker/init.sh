#!/bin/sh
set -eu
python manage.py migrate --noinput
python manage.py sync_earthquakes --enqueue