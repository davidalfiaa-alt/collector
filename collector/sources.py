"""Data sources. Each source is a top-level function(params) -> list[dict].

Sources run inside a child process (so a hung source can be killed), which is
why they must be plain importable functions registered in SOURCES.

Raise RetryableError for transient problems (network, 5xx, rate limits) and
any other exception for permanent ones (bad config, 4xx) - those fail fast.
"""
import json
import random
import time
import urllib.error
import urllib.request


class RetryableError(Exception):
    """Transient failure; the runner will retry with backoff."""


def http_json(params):
    """GET a JSON endpoint. params: url, headers?, records_path?, timeout?"""
    req = urllib.request.Request(params["url"], headers=params.get("headers", {}))
    try:
        with urllib.request.urlopen(req, timeout=params.get("timeout", 30)) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 429 or e.code >= 500:
            raise RetryableError("HTTP %d from %s" % (e.code, params["url"]))
        raise
    except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
        raise RetryableError("network error: %s" % e)

    for key in params.get("records_path", []):
        data = data[key]
    if isinstance(data, dict):
        data = [data]
    return data


def mock_flaky(params):
    """Synthetic source for demos/tests. Fails, hangs and emits outliers on purpose.

    params: count, fail_rate, hang_rate, hang_seconds, outlier_rate,
            bad_record_rate, seed
    """
    rng = random.Random(params.get("seed"))
    if rng.random() < params.get("hang_rate", 0.0):
        time.sleep(params.get("hang_seconds", 3600))
    if rng.random() < params.get("fail_rate", 0.0):
        raise RetryableError("simulated transient failure")

    records = []
    for i in range(params.get("count", 10)):
        price = rng.gauss(100, 5)
        if rng.random() < params.get("outlier_rate", 0.0):
            price *= rng.choice([0.2, 5])
        rec = {"id": "item-%d" % i, "price": round(price, 2), "stock": rng.randint(0, 50)}
        if rng.random() < params.get("bad_record_rate", 0.0):
            rec["price"] = rng.choice([None, -1, "n/a"])
        records.append(rec)
    return records


SOURCES = {
    "http_json": http_json,
    "mock_flaky": mock_flaky,
}
