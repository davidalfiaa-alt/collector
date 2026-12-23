"""Anomaly detection against stored history.

Uses robust z-scores (median / MAD) so a few past outliers don't hide new ones.
"""
import statistics


def robust_z(value, history, min_history=10):
    """Robust z-score of value vs history; None if history is too short."""
    if len(history) < min_history:
        return None
    med = statistics.median(history)
    mad = statistics.median(abs(x - med) for x in history)
    if mad == 0:
        return None if value == med else float("inf")
    return 0.6745 * (value - med) / mad


def detect(records, schema, cfg, history_lookup, count_history, record_count=None):
    """Return list of anomaly dicts: {key, kind, detail, severity}.

    history_lookup(key, field) -> list of past numeric values for that record key.
    count_history -> list of past (total) record counts for this source.
    record_count -> this run's total count; defaults to len(records).
    """
    threshold = cfg.get("z_threshold", 3.5)
    min_history = cfg.get("min_history", 10)
    fields = cfg.get("fields") or [
        f for f, r in schema.get("fields", {}).items() if r.get("type") in ("number", "integer")
    ]
    key_field = schema.get("key")
    found = []

    for rec in records:
        if not isinstance(rec, dict):
            continue
        key = str(rec.get(key_field)) if key_field else None
        for f in fields:
            v = rec.get(f)
            if not isinstance(v, (int, float)) or isinstance(v, bool) or key is None:
                continue
            z = robust_z(v, history_lookup(key, f), min_history)
            if z is not None and abs(z) > threshold:
                found.append({
                    "key": key, "kind": "outlier",
                    "detail": "%s=%r (robust z=%.1f)" % (f, v, z),
                    "severity": "high" if abs(z) > threshold * 2 else "medium",
                })

    if record_count is None:
        record_count = len(records)
    z = robust_z(record_count, count_history, min_history)
    if z is not None and abs(z) > threshold:
        found.append({
            "key": None, "kind": "volume",
            "detail": "record count %d vs median %s" % (record_count, statistics.median(count_history)),
            "severity": "high",
        })
    return found
