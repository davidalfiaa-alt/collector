# collector — unattended data-collection framework

תשתית אוטומציה לאיסוף נתונים: ריצות ארוכות ללא השגחה, טיפול ב-Timeouts וניסיונות חוזרים, אימות הפלט וסימון חריגות.

Pure Python standard library (3.8+), no dependencies.

**מדריך הפעלה בעברית: [GUIDE.he.md](GUIDE.he.md)**

## Quick start

```bash
python -m collector run -c config.example.json                                  # one cycle (cron / Task Scheduler)
python -m collector run -c config.example.json --loop --interval 300            # run until Ctrl+C / SIGTERM
python -m collector report -c config.example.json --hours 24                    # summary + latest anomalies
python -m unittest discover -s tests -t .
```

The example config uses `mock_flaky`, a source that fails, hangs and emits outliers and
bad records on purpose, so you can watch every mechanism work.

## How a job runs

```
collect ──► validate ──► store (SQLite) ──► detect anomalies ──► alert (log + alerts.jsonl)
  │
  ├─ each attempt runs in a child process, killed after `timeout` seconds (hard timeout, even for hung C calls)
  ├─ transient errors (RetryableError, timeout, crashed worker, HTTP 429/5xx) → exponential backoff + full jitter
  ├─ permanent errors (4xx, bad config, bugs in the source) → fail fast, no retries
  └─ circuit breaker: after N consecutive failed runs, skip the job for `cooldown` seconds
```

Unattended-run safeguards: one crashing job never stops the cycle; SIGINT/SIGTERM finish the
current cycle and then exit cleanly; the log file rotates (5 × 5 MB); `run` exits 1 if any job
didn't finish `ok` (useful for cron alerting).

## Validation & anomaly flags

| kind | meaning | severity |
|---|---|---|
| `collection_failed` | all attempts failed | high |
| `validation` | batch rule broken: `min_records`, duplicate `key`, `max_invalid_ratio` | high (run status = `invalid`) |
| `invalid_record` | field rule broken: `type`, `required`, `min`/`max`, `pattern`, `enum` | medium |
| `outlier` | numeric field far from **that record's** history (robust z-score, median/MAD) | medium / high (> 2× threshold) |
| `volume` | record count far from the source's history | high |

Anomaly tuning per job: `"anomaly": {"z_threshold": 3.5, "min_history": 10, "fields": ["price"]}`.
Every flag goes to the `anomalies` table, the log, and (if `alerts_file` is set) one JSON line in
`alerts.jsonl`, which is easy to tail or forward to Slack/email.

## Adding a source

Write a top-level function `fn(params) -> list[dict]` in `collector/sources.py`, add it to `SOURCES`,
and raise `RetryableError` for anything transient. `http_json` is a ready-made generic JSON API source
(see the disabled `github-status` job in the example config).

## Layout

```
collector/runner.py     timeouts (child process) + retry/backoff
collector/validate.py   declarative schema checks
collector/anomaly.py    robust z-score outlier / volume detection
collector/store.py      SQLite: runs, records, anomalies
collector/pipeline.py   per-job orchestration, circuit breaker, alerts
collector/__main__.py   CLI, loop mode, graceful shutdown
```
