"""Execution engine: hard timeouts via child processes + retries with backoff."""
import logging
import multiprocessing as mp
import queue
import random
import time

from . import sources

log = logging.getLogger(__name__)


class AttemptTimeout(Exception):
    pass


class AttemptFailed(Exception):
    def __init__(self, message, retryable):
        super().__init__(message)
        self.retryable = retryable


def _child(source_name, params, out):
    try:
        out.put(("ok", sources.SOURCES[source_name](params)))
    except sources.RetryableError as e:
        out.put(("err", "%s: %s" % (type(e).__name__, e), True))
    except Exception as e:  # permanent failure
        out.put(("err", "%s: %s" % (type(e).__name__, e), False))


def run_with_timeout(source_name, params, timeout):
    """Run one fetch in a child process; kill it if it exceeds `timeout` seconds."""
    out = mp.Queue()
    proc = mp.Process(target=_child, args=(source_name, params, out), daemon=True)
    proc.start()
    deadline = time.monotonic() + timeout
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise AttemptTimeout("exceeded %.1fs" % timeout)
            try:
                # Drain before join: a child blocked on a full pipe never exits.
                msg = out.get(timeout=min(0.25, remaining))
                break
            except queue.Empty:
                if not proc.is_alive() and out.empty():
                    raise AttemptFailed("worker died (exit code %s)" % proc.exitcode, True)
    finally:
        if proc.is_alive():
            proc.terminate()
        proc.join(5)

    if msg[0] == "ok":
        return msg[1]
    raise AttemptFailed(msg[1], msg[2])


def backoff_delay(attempt, base, cap):
    """Exponential backoff with full jitter. attempt is 1-based."""
    return random.uniform(0, min(cap, base * (2 ** (attempt - 1))))


def run_job(job, sleep=time.sleep):
    """Run a job with retries. Returns dict(status, records, attempts, errors)."""
    retry = job.get("retry", {})
    max_attempts = retry.get("max_attempts", 3)
    base = retry.get("backoff_base", 1.0)
    cap = retry.get("backoff_max", 60.0)
    timeout = job.get("timeout", 30)

    errors = []
    for attempt in range(1, max_attempts + 1):
        try:
            records = run_with_timeout(job["source"], job.get("params", {}), timeout)
            log.info("[%s] attempt %d ok (%d records)", job["name"], attempt, len(records))
            return {"status": "ok", "records": records, "attempts": attempt, "errors": errors}
        except AttemptTimeout as e:
            errors.append("attempt %d timeout: %s" % (attempt, e))
            retryable = True
        except AttemptFailed as e:
            errors.append("attempt %d: %s" % (attempt, e))
            retryable = e.retryable
        log.warning("[%s] %s", job["name"], errors[-1])
        if not retryable:
            break
        if attempt < max_attempts:
            delay = backoff_delay(attempt, base, cap)
            log.info("[%s] retrying in %.1fs", job["name"], delay)
            sleep(delay)

    return {"status": "failed", "records": [], "attempts": attempt, "errors": errors}
