# Commands to install, run, recover and benchmark earthquake-three-arena


## 1. Install prerequisites and clone the application

I assume You have installed the following tools in your local. 
Thy are all required to run the application: 

```bash
git --version
curl --version
docker --version
docker compose version
```

From the parent directory where you want the checkout, clone the implementation:

```bash
git clone https://github.com/MarioFrisuelos/earthquake-three-arena.git
cd earthquake-three-arena
pwd
git checkout prototype-1
ls compose.yaml Dockerfile pyproject.toml poetry.lock .env.example
```

<br>

## 2. Configure the local installation

***Create `.env` from the supplied example***

The example defaults are:

| Setting | Default | Purpose |
| --- | --- | --- |
| `API_PORT` | `8004` | API host port, bound to `127.0.0.1` |
| `POSTGRES_PASSWORD` | `quakes-local-only` | Local database password |
| `DJANGO_SECRET_KEY` | Local example value | Django secret |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1,api` | Accepted HTTP hostnames |
| `IMPORT_DAYS` | `90` | History requested when the first checkpoint is created |
| `OVERLAP_DAYS` | `7` | Recent history replayed after a prior successful import |
| `SYNC_INTERVAL_SECONDS` | `3600` | Scheduled import interval |

<br>

## 3. Build the images and run the installation checks

```bash
docker compose --profile qa build api qa

docker compose run --rm qa
```

<br>

## 4. Start the complete application

If you're <span style="color: #22c55e;">GREEN</span> very <span style="color: #22c55e;">GREEN</span> right now that's a good signal! 

***We can start the APP now!***

```bash
docker compose up --build -d
docker compose ps -a

curl -i http://localhost:8004/health/
curl -s http://localhost:8004/api/v1/sync-status/

docker compose logs --tail=100 init worker scheduler
```

| Service | Expected state |
| --- | --- |
| `db`, `redis` | Running and healthy |
| `init` | Exited with code 0; this is normal |
| `api` | Running, then healthy |
| `worker`, `scheduler` | Running; inspect logs for readiness and task activity |

***IMPORTANT!*** -> The first HTTP request can race API startup. If it cannot connect yet, wait for API health and retry the two curl commands:


```bash
docker compose up -d --wait --wait-timeout 180

curl -i http://localhost:8004/health/
curl -s http://localhost:8004/api/v1/sync-status/
```

Health should return HTTP 200 with: 
`{"status":"ready","database":"ok"}`.

This checks API/database readiness; it does not wait for the initial import.


<br>

# 5. Follow the first import until completion

```bash
docker compose logs -f worker
```

Containers keep running... Then check:

```bash
curl -s http://localhost:8004/api/v1/sync-status/

docker compose logs --tail=100 scheduler worker
```


- Repeat the status request until the latest run is `completed`, `last_success_at`
is set, and `stale` is false. 
- Before that, `not_imported`, `running` or a partly
populated API can be expected. 
- Committed windows become readable during import.
- There is no fixed real-source row count or completion time. 
- If a run fails (NOT GOOD), inspect its error and use section bellow "HERE IT GO AGAIN!"

<br>

# 6. Check API reads, filters, pagination and documentation

```bash
curl -i 'http://localhost:8004/api/v1/earthquakes/?page_size=2'

curl -s 'http://localhost:8004/api/v1/earthquakes/?min_magnitude=4&max_magnitude=7&page_size=5'

curl -s -H 'Accept: application/vnd.oai.openapi+json' http://localhost:8004/api/schema/

curl -I http://localhost:8004/api/docs/
```

# 7. Queue another import and inspect persisted data

```bash
docker compose exec api python manage.py sync_earthquakes --enqueue

docker compose logs --tail=100 worker

curl -s http://localhost:8004/api/v1/sync-status/
```

***The enqueue command should returns a task ID***

Inspect identity uniqueness, the checkpoint and recent runs:

```bash
docker compose exec -T db psql -U quakes -d quakes -c \
  'SELECT count(*) AS rows, count(DISTINCT source_id) AS identities FROM earthquakes_earthquake;'

docker compose exec -T db psql -U quakes -d quakes -c \
  'SELECT history_start, completed_until, last_success_at FROM earthquakes_syncstate;'

docker compose exec -T db psql -U quakes -d quakes -c \
  'SELECT id, status, processed, rejected, windows, error FROM earthquakes_syncrun ORDER BY id DESC LIMIT 5;'
```

***IMPORTANT!*** 

- Rows and identities must match. 
- Processed counts valid unique records handled per window, including unchanged replays; 
    - it is not the number of inserted rows!

#### -> LOOK THIS! You can run the process sync!

For a synchronous manual import, use this **instead of enqueueing** when no other importer is active:

```bash
docker compose exec api python manage.py sync_earthquakes
```

It blocks until finished and bypasses Celery transient-error retry handling.

<br>

# 8. Verify the scheduler

Observe enqueueing and the worker executing an import:
```bash
docker compose logs -f scheduler worker
```

In case you want to resume stopped containers run: 

```bash
docker compose start worker scheduler

docker compose logs --tail=100 worker scheduler
```

<br>

# 9. Restart services or stop and resume the whole stack

Restart only the worker, retaining its current image and environment:

```bash
docker compose restart --no-deps -t 120 worker

docker compose ps worker

docker compose logs --tail=100 worker
```

The 120-second grace period can still expire during a long import. 

For prompt recovery after an interruption check section: "HERE IT GO AGAIN!"

To restart only the API or only Beat, choose the corresponding command:

```bash
docker compose restart --no-deps -t 30 api

docker compose restart --no-deps -t 30 scheduler
```

IMPORTANT! To stop/remove the whole stack **while retaining named database/Redis volumes**:

```bash
docker compose down --timeout 120
```

To resume it later, from the same repository and Compose project:

```bash
docker compose up -d
docker compose ps -a

curl -i http://localhost:8004/health/
curl -s http://localhost:8004/api/v1/sync-status/

docker compose logs --tail=100 init worker scheduler
```

- Rows and checkpoints will survive. 
- Init runs again and queues a safe import.
- Retry HTTP checks after API startup if necessary.


# 10. Apply application or configuration changes

***IMPORTANT***
- Runtime source is copied into the image. 
- Restarting a container does not load edited source or changed `.env` values.

For a change shared by the: API, importer, settings or migrations, first include any required generated migrations in the source, then you must run again:

```bash
docker compose --profile qa build api qa

docker compose run --rm qa
```

After QA passes, recreate the stack so init definitely reruns migrations. 

This briefly stops the application and retains all named volumes:

```bash
docker compose down --timeout 120
docker compose up --build -d

docker compose ps -a

docker compose logs --tail=100 init api worker scheduler

curl -i http://localhost:8004/health/
curl -s http://localhost:8004/api/v1/sync-status/
```

If you place a change confined to worker code, with the initialized stack already running:

```bash
docker compose build worker

docker compose up -d --no-deps --force-recreate --timeout 120 worker

docker compose logs --tail=100 worker
```

#### KEEP IN MIND: 

- For worker-only environment changes, use the recreate command; ***rebuilding is needed only for image changes.*** 
- Other containers retain their existing source and environment, even though the application services share an image tag.

<BR>

# 11. HERE IT GO AGAIN! -> Debugging! Your favourite part! 

***How to Diagnose failures and recover interrupted imports?***

Start with status and logs:

```bash
docker compose ps -a

docker compose logs --tail=100 db redis init api worker scheduler

curl -i http://localhost:8004/health/

curl -s http://localhost:8004/api/v1/sync-status/
```

<br>
<br>

For an init failure, fix the cause shown in its logs, then rerun the startup chain. `--force-recreate init` is for a **failed** init after dependencies have
been restored:

```bash
docker compose up -d --wait --wait-timeout 120 db redis

docker compose up -d --no-deps --force-recreate init

docker compose logs --tail=100 init

docker compose up -d
docker compose ps -a
```

<br>
<br>

If the worker stopped, USGS was unavailable, or an import was interrupted, restore the failing dependency/network first, then run:

```bash
docker compose up -d db redis worker scheduler api
docker compose logs --tail=100 worker

docker compose exec api python manage.py sync_earthquakes --enqueue
docker compose logs -f worker
```

<br>
<br>

After leaving the log view, inspect recovery:

```bash
curl -s http://localhost:8004/api/v1/sync-status/

docker compose exec -T db psql -U quakes -d quakes -c \
  'SELECT history_start, completed_until, last_success_at FROM earthquakes_syncstate;'

docker compose exec -T db psql -U quakes -d quakes -c \
  'SELECT id, status, processed, rejected, windows, error FROM earthquakes_syncrun ORDER BY id DESC LIMIT 5;'
```

- Committed windows remain. The next importer marks an abandoned `running` entry as `interrupted` and resumes using the checkpoint, with overlap after prior success. 
- An ordinary source exception can instead leave a `failed` run. Require a new completed run and `stale=false` to establish recovery. - Redis redelivery after worker loss can take up to its six-hour visibility timeout; explicit enqueueing requests prompt recovery, while locks and upserts protect repeated work. 
- ***Do not delete checkpoints or volumes to resume an import.***

<br>
<br>

For port conflicts, stop the other listener or change `API_PORT` in `.env`, then:

```bash
docker compose up -d api
```

- Use the new port in every curl request. HTTP 503 from health points to database availability; 
    - HTTP 200 with stale/empty data points to import progress and worker logs. 
- IMPORTANT! ***A running worker container alone does not establish task consumption.***


## 13. Optional complete reset >> DELETES LOCAL DATA 

Commonly known as ***NUKE PROTOCOL***

Use this only when intentionally discarding this final Compose project's PostgreSQL and Redis volumes: imported rows, checkpoints, run history, queued tasks and any benchmark database will be deleted. 

***It is not the recovery path***

```bash
docker compose down --volumes --timeout 120

docker compose up --build -d
docker compose ps -a

curl -i http://localhost:8004/health/

curl -s http://localhost:8004/api/v1/sync-status/
```

Wait for the new initial import as in ***section 5***. 
> Use ordinary `down` without `--volumes` when you want to preserve data.


# 14. OPTIONAL Benchmarks — run last in a dedicated database

- The benchmark seeds synthetic records and prints SQL plus
`EXPLAIN (ANALYZE, BUFFERS)` for four query shapes. 
- It requires a database name ending in `_benchmark` and replaces that database's earthquake table on each invocation. 
- It must not run against the live `quakes` database.

Ensure the runtime image and database are available:

```bash
docker compose build api

docker compose up -d --wait --wait-timeout 120 db

docker compose exec -T db pg_isready -U quakes -d quakes

mkdir -p docs
```

<br>

Create `quakes_benchmark` if it does not already exist. 
This block is safe to repeat and does not drop an existing database:

```bash
docker compose exec -T db psql -v ON_ERROR_STOP=1 -U quakes -d postgres <<'SQL'
SELECT 'CREATE DATABASE quakes_benchmark OWNER quakes'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'quakes_benchmark')
\gexec
SQL
```

<br>

Optional short smoke benchmark (1,000 rows):

```bash
docker compose run --rm --no-deps -e POSTGRES_DB=quakes_benchmark api \
  python manage.py benchmark_queries --rows 1000 > docs/query-plans-smoke.txt
```

<br>

Then run the main benchmark (1,000,000 rows). 
It replaces the smoke data and applies migrations automatically in the dedicated database:

```bash
docker compose run --rm --no-deps -e POSTGRES_DB=quakes_benchmark api \
  python manage.py benchmark_queries --rows 1000000 > docs/query-plans-raw.txt
```

<br>

The database override applies only to the temporary container. Check the command exits successfully before inspecting its saved output:

```bash
cat docs/query-plans-raw.txt
docker compose exec -T db psql -U quakes -d quakes_benchmark -c \
  'SELECT count(*) AS synthetic_rows FROM earthquakes_earthquake;'
docker compose exec -T db psql -U quakes -d quakes -c \
  "SELECT count(*) AS synthetic_rows_in_live_db FROM earthquakes_earthquake WHERE source_id LIKE 'benchmark-%';"
```

<br>

Expected: 1,000,000 rows in the benchmark database and **0 synthetic rows in the live database**. 

The output includes `first_page`, `deep_cursor`, `selective_time`
and `magnitude_page` plans. Accepted sizes are 1,000–10,000,000 rows.

Record the Docker engine resources, versions and concurrent workload alongside the plans so timing comparisons have context:

```bash
docker version > docs/benchmark-docker-version.txt

docker compose version > docs/benchmark-compose-version.txt

docker info --format 'CPUs={{.NCPU}} MemoryBytes={{.MemTotal}} ServerVersion={{.ServerVersion}}' \
  > docs/benchmark-engine-resources.txt

docker compose ps -a > docs/benchmark-services.txt

docker compose exec -T db psql -U quakes -d quakes_benchmark -c 'SELECT version();' \
  > docs/benchmark-postgres-version.txt
```


#### DO NOT FORGET!

- Also note the host hardware, Docker resource limits, whether imports were active, and whether each run used warm or cold caches.
- These are database query timings, not end-to-end API latency or a load test. The API still uses its live database; 
    - ***do not repoint the running API, worker or scheduler to the synthetic database.***

<br><br>

# That's all, folks!