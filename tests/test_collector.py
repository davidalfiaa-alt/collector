import time
import unittest
from unittest import mock

from collector import anomaly, runner, validate
from collector.pipeline import Pipeline
from collector.store import Store

SCHEMA = {
    "key": "id",
    "min_records": 3,
    "max_invalid_ratio": 0.5,
    "fields": {
        "id": {"type": "string", "required": True},
        "price": {"type": "number", "required": True, "min": 0},
    },
}


class TimeoutTests(unittest.TestCase):
    def test_hung_source_is_killed(self):
        t0 = time.monotonic()
        with self.assertRaises(runner.AttemptTimeout):
            runner.run_with_timeout("mock_flaky", {"hang_rate": 1, "hang_seconds": 60}, timeout=2)
        self.assertLess(time.monotonic() - t0, 10)

    def test_success_in_child(self):
        recs = runner.run_with_timeout("mock_flaky", {"count": 4, "seed": 1}, timeout=20)
        self.assertEqual(len(recs), 4)

    def test_permanent_error_not_retryable(self):
        with self.assertRaises(runner.AttemptFailed) as cm:
            runner.run_with_timeout("http_json", {}, timeout=20)  # KeyError: url
        self.assertFalse(cm.exception.retryable)


class RetryTests(unittest.TestCase):
    JOB = {"name": "j", "source": "x", "retry": {"max_attempts": 4}}

    def test_retries_then_succeeds(self):
        effects = [runner.AttemptTimeout("t"), runner.AttemptFailed("boom", True), [{"id": "a"}]]
        sleeps = []
        with mock.patch.object(runner, "run_with_timeout", side_effect=effects):
            res = runner.run_job(self.JOB, sleep=sleeps.append)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["attempts"], 3)
        self.assertEqual(len(sleeps), 2)

    def test_gives_up_after_max_attempts(self):
        with mock.patch.object(runner, "run_with_timeout", side_effect=runner.AttemptTimeout("t")):
            res = runner.run_job(self.JOB, sleep=lambda s: None)
        self.assertEqual((res["status"], res["attempts"]), ("failed", 4))

    def test_permanent_error_fails_fast(self):
        with mock.patch.object(runner, "run_with_timeout", side_effect=runner.AttemptFailed("400", False)):
            res = runner.run_job(self.JOB, sleep=lambda s: None)
        self.assertEqual((res["status"], res["attempts"]), ("failed", 1))

    def test_backoff_is_capped(self):
        for attempt in range(1, 20):
            self.assertLessEqual(runner.backoff_delay(attempt, 1, 30), 30)


class ValidationTests(unittest.TestCase):
    def test_record_rules(self):
        self.assertEqual(validate.validate_record({"id": "a", "price": 1.5}, SCHEMA), [])
        self.assertEqual(len(validate.validate_record({"id": "a", "price": -1}, SCHEMA)), 1)
        self.assertEqual(len(validate.validate_record({"price": "n/a"}, SCHEMA)), 2)
        self.assertEqual(len(validate.validate_record({"id": "a", "price": True}, SCHEMA)), 1)

    def test_batch_rules(self):
        recs = [{"id": "a", "price": 1}, {"id": "a", "price": -5}]
        _, batch = validate.validate_batch(recs, SCHEMA)
        self.assertEqual(len(batch), 2)  # too few + duplicate key (50% invalid is allowed)


class AnomalyTests(unittest.TestCase):
    def test_robust_z(self):
        hist = [100, 101, 99, 100, 102, 98, 100, 101, 99, 100]
        self.assertLess(abs(anomaly.robust_z(100.5, hist)), 1)
        self.assertGreater(anomaly.robust_z(500, hist), 10)
        self.assertIsNone(anomaly.robust_z(500, hist[:3]))

    def test_detect_outlier_and_volume(self):
        hist = [100, 101, 99, 100, 102, 98, 100, 101, 99, 100]
        found = anomaly.detect([{"id": "a", "price": 500}], SCHEMA, {},
                               lambda k, f: hist, [20, 20, 21, 19, 20, 20, 21, 19, 20, 20])
        self.assertEqual(sorted(a["kind"] for a in found), ["outlier", "volume"])


class PipelineTests(unittest.TestCase):
    def make(self, records_seq):
        job = dict(name="p", source="x", schema=SCHEMA, retry={"max_attempts": 2},
                   circuit_breaker={"failures": 2, "cooldown": 3600})
        pipe = Pipeline({"jobs": [job]}, store=Store(":memory:"), sleep=lambda s: None)
        patcher = mock.patch.object(runner, "run_with_timeout", side_effect=records_seq)
        patcher.start()
        self.addCleanup(patcher.stop)
        return pipe, job

    def anomalies(self, pipe):
        return [r[0] for r in pipe.store.db.execute("SELECT kind FROM anomalies")]

    def test_flags_outlier_after_history_builds(self):
        normal = [[{"id": "a", "price": 100 + i % 3}, {"id": "b", "price": 50}, {"id": "c", "price": 10}]
                  for i in range(10)]
        spike = [{"id": "a", "price": 1000}, {"id": "b", "price": 50}, {"id": "c", "price": 10}]
        pipe, job = self.make(normal + [spike])
        for _ in range(10):
            self.assertEqual(pipe.run_job(job), "ok")
        self.assertEqual(self.anomalies(pipe), [])
        self.assertEqual(pipe.run_job(job), "ok")
        self.assertEqual(self.anomalies(pipe), ["outlier"])

    def test_invalid_records_do_not_trigger_volume_alert(self):
        good = [{"id": "a", "price": 1}, {"id": "b", "price": 2}, {"id": "c", "price": 3}]
        bad = [{"id": "a", "price": 1}, {"id": "b", "price": -2}, {"id": "c", "price": 3}]
        pipe, job = self.make([good] * 10 + [bad])
        for _ in range(11):
            pipe.run_job(job)
        self.assertEqual(self.anomalies(pipe), ["invalid_record"])

    def test_invalid_batch_and_records_flagged(self):
        pipe, job = self.make([[{"id": "a", "price": -1}]])
        self.assertEqual(pipe.run_job(job), "invalid")
        self.assertEqual(sorted(self.anomalies(pipe)), ["invalid_record", "validation", "validation"])

    def test_circuit_breaker_opens(self):
        pipe, job = self.make(runner.AttemptTimeout("t") for _ in range(100))
        self.assertEqual(pipe.run_job(job), "failed")
        self.assertEqual(pipe.run_job(job), "failed")
        self.assertEqual(pipe.run_job(job), "skipped")

    def test_job_crash_does_not_stop_cycle(self):
        pipe, job = self.make([])
        with mock.patch.object(Pipeline, "run_job", side_effect=RuntimeError("bug")):
            self.assertEqual(pipe.run_cycle(), {"p": "error"})


if __name__ == "__main__":
    unittest.main()
