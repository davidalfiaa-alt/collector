"""Per-job pipeline: collect -> validate -> store -> detect anomalies -> alert."""
import json
import logging
import time

from . import anomaly, runner, validate
from .store import Store

log = logging.getLogger(__name__)


class Pipeline:
    def __init__(self, config, store=None, sleep=time.sleep):
        self.config = config
        self.store = store or Store(config.get("db", "collector.db"))
        self.alerts_file = config.get("alerts_file")
        self.sleep = sleep

    def _alert(self, job, run_id, items):
        if not items:
            return
        self.store.save_anomalies(run_id, job, items)
        for a in items:
            log.warning("[%s] ANOMALY %s/%s key=%s: %s", job, a["kind"], a["severity"], a["key"], a["detail"])
        if self.alerts_file:
            with open(self.alerts_file, "a", encoding="utf-8") as f:
                for a in items:
                    f.write(json.dumps(dict(a, job=job, run_id=run_id, ts=time.time())) + "\n")

    def _breaker_open(self, job):
        cfg = job.get("circuit_breaker", {})
        threshold = cfg.get("failures", 5)
        cooldown = cfg.get("cooldown", 900)
        if self.store.consecutive_failures(job["name"]) < threshold:
            return False
        last = self.store.last_run_time(job["name"]) or 0
        return time.time() - last < cooldown

    def run_job(self, job):
        """Run one job end-to-end. Returns the final run status."""
        name = job["name"]
        schema = job.get("schema", {})
        run_id = self.store.start_run(name)

        if self._breaker_open(job):
            log.error("[%s] circuit breaker open, skipping", name)
            self.store.finish_run(run_id, "skipped", 0, 0, ["circuit breaker open"])
            return "skipped"

        result = runner.run_job(job, sleep=self.sleep)
        if result["status"] == "failed":
            self.store.finish_run(run_id, "failed", result["attempts"], 0, result["errors"])
            self._alert(name, run_id, [{
                "key": None, "kind": "collection_failed", "severity": "high",
                "detail": "; ".join(result["errors"][-3:]),
            }])
            return "failed"

        records = result["records"]
        per_record, batch_issues = validate.validate_batch(records, schema)
        self.store.save_records(run_id, name, schema.get("key"), records, per_record)

        flagged = [{"key": None, "kind": "validation", "severity": "high", "detail": i} for i in batch_issues]
        for rec, issues in zip(records, per_record):
            if issues:
                key = rec.get(schema.get("key")) if isinstance(rec, dict) else None
                flagged.append({"key": None if key is None else str(key), "kind": "invalid_record",
                                "severity": "medium", "detail": "; ".join(issues)})

        valid = [r for r, i in zip(records, per_record) if not i]
        flagged += anomaly.detect(
            valid, schema, job.get("anomaly", {}),
            lambda key, field: self.store.field_history(name, key, field, before_run=run_id),
            self.store.count_history(name, before_run=run_id),
            record_count=len(records),
        )
        status = "invalid" if batch_issues else "ok"
        self.store.finish_run(run_id, status, result["attempts"], len(records), result["errors"])
        self._alert(name, run_id, flagged)
        log.info("[%s] %s: %d records, %d invalid, %d flags",
                 name, status, len(records), len(records) - len(valid), len(flagged))
        return status

    def run_cycle(self):
        statuses = {}
        for job in self.config["jobs"]:
            if job.get("enabled", True):
                try:
                    statuses[job["name"]] = self.run_job(job)
                except Exception:  # never let one job kill an unattended run
                    log.exception("[%s] unexpected pipeline error", job["name"])
                    statuses[job["name"]] = "error"
        return statuses
