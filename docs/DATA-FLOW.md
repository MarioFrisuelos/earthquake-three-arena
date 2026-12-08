# How EarthQuake 3 Arena works: ingestion and API data flow

The application does two jobs:

1. **Ingest data:** fetch earthquakes from the external USGS API, check and transform them, then save them in PostgreSQL. This task normally runs in the background.
2. **Serve data:** accept a client's HTTP request, query the earthquakes already stored in PostgreSQL, and return a page of results or a single earthquake. This runs in the API process.

- PostgreSQL connects these flows: the importer writes records and the API reads them. 
- A normal list or detail request does not start an import or wait for USGS.

<br>

```mermaid
flowchart TD
    Init[Startup init command] --> Queue[Redis task queue]
    Beat[Celery Beat scheduler] --> Queue
    Queue --> Worker[Celery worker]
    Worker --> Ingestion[Ingestion functions]
    Ingestion --> USGS[External USGS API]
    USGS --> Ingestion
    Ingestion --> DB[(PostgreSQL)]
    Client[Browser or curl] --> Web[Gunicorn and Django view]
    Web --> DB
    DB --> Web
    Web --> Client
```

<br>

> For example, the worker can be importing September's earthquakes while a client reads the records already saved. 

> Each completed import window becomes available without waiting for the whole import to finish.
