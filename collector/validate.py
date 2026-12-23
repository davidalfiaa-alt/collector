"""Record validation against a small declarative schema.

schema = {
  "key": "id",
  "min_records": 5,
  "fields": {
    "price": {"type": "number", "required": true, "min": 0, "max": 10000},
    "id":    {"type": "string", "required": true, "pattern": "^item-"}
  }
}
"""
import re

_TYPES = {
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "string": lambda v: isinstance(v, str),
    "boolean": lambda v: isinstance(v, bool),
}


def validate_record(record, schema):
    """Return a list of issue strings (empty == valid)."""
    if not isinstance(record, dict):
        return ["record is not an object"]
    issues = []
    for name, rule in schema.get("fields", {}).items():
        value = record.get(name)
        if value is None:
            if rule.get("required"):
                issues.append("%s: missing" % name)
            continue
        expected = rule.get("type")
        if expected and not _TYPES[expected](value):
            issues.append("%s: expected %s, got %r" % (name, expected, value))
            continue
        if "min" in rule and value < rule["min"]:
            issues.append("%s: %r < min %r" % (name, value, rule["min"]))
        if "max" in rule and value > rule["max"]:
            issues.append("%s: %r > max %r" % (name, value, rule["max"]))
        if "pattern" in rule and not re.search(rule["pattern"], value):
            issues.append("%s: %r does not match %s" % (name, value, rule["pattern"]))
        if "enum" in rule and value not in rule["enum"]:
            issues.append("%s: %r not in %r" % (name, value, rule["enum"]))
    return issues


def validate_batch(records, schema):
    """Return (per-record issue lists, batch-level issues)."""
    per_record = [validate_record(r, schema) for r in records]
    batch_issues = []
    if len(records) < schema.get("min_records", 0):
        batch_issues.append("only %d records, expected >= %d" % (len(records), schema["min_records"]))
    key = schema.get("key")
    if key:
        keys = [r.get(key) for r in records if isinstance(r, dict)]
        dupes = sorted({str(k) for k in keys if keys.count(k) > 1})
        if dupes:
            batch_issues.append("duplicate keys: %s" % ", ".join(dupes[:10]))
    invalid = sum(1 for i in per_record if i)
    max_ratio = schema.get("max_invalid_ratio")
    if records and max_ratio is not None and invalid / len(records) > max_ratio:
        batch_issues.append("%d/%d records invalid (> %.0f%%)" % (invalid, len(records), max_ratio * 100))
    return per_record, batch_issues
