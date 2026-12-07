# Earthquake 3 Arena – PROTOTYPE 1

This solution implements the proposed **Track 02: "Ingest and Serve at Scale"** option.

---

## Dependencies

Track 2 is about importing public data regularly, storing it in PostgreSQL, then serving it through a fast API with filtering and pagination.

### Core dependencies for Track 2

- **Python** — Versions >=3.11,<3.12
- **Django** — Framework that handles the application structure, database models and migrations.
- **Django REST Framework** — Provides the API, including validation, serialization and pagination.
- **PostgreSQL** — Stores the imported records. Indexes help keep queries fast as the dataset grows.
- **Celery** — Runs imports in the background so they do not slow down API requests. Celery Beat schedules regular imports.
- **Redis** — Holds the task messages that Celery workers pick up and process.

### Additional packages used

These are implementation choices rather than specific Track 2 requirements.

- **Requests** — Downloads earthquake data from the public USGS API.
- **Psycopg** — Allows Django to connect to PostgreSQL.
- **Gunicorn** — Runs the Django application and serves HTTP requests.
- **drf-spectacular** — Generates the API schema and interactive documentation.

### Development tools

- **Poetry** — Manages Python dependencies and their locked versions.
- **Docker and Docker Compose** — Run the app and its services together.
- **pytest and pytest-django** — Test the API. Imports and failure recovery.
- **Ruff** — Checks code quality and formatting.

<br>

*** IMPORTANT ***
The app still needs to handle: 
- Duplicate records 
- Partial failures
- Messy data correctly.


---

**Author:** Mario Frisuelos  
**Last updated:** 7th December 2026  
**Version:** 1.0