#!/bin/sh
set -eu
ruff check --no-cache src tests
ruff format --check --no-cache src tests
python src/manage.py check
python src/manage.py makemigrations --check --dry-run
python src/manage.py spectacular --validate --fail-on-warn --file /tmp/schema.yaml
python -m pytest -p no:cacheprovider "$@"
