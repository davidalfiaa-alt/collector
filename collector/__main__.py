"""CLI.

  python -m collector run -c config.json                  # one cycle (cron-friendly)
  python -m collector run -c config.json --loop --interval 300
  python -m collector report -c config.json --hours 24
"""
import argparse
import datetime
import json
import logging
import logging.handlers
import signal
import sys
import time

from .pipeline import Pipeline
from .store import Store

_stop = False


def _request_stop(signum, frame):
    global _stop
    _stop = True
    logging.getLogger("collector").info("stop requested (signal %s), finishing current cycle", signum)


def _setup_logging(config):
    handlers = [logging.StreamHandler(sys.stdout)]
    if config.get("log_file"):
        handlers.append(logging.handlers.RotatingFileHandler(
            config["log_file"], maxBytes=5_000_000, backupCount=5, encoding="utf-8"))
    logging.basicConfig(level=config.get("log_level", "INFO"), handlers=handlers,
                        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")


def cmd_run(config, args):
    signal.signal(signal.SIGINT, _request_stop)
    signal.signal(signal.SIGTERM, _request_stop)
    pipeline = Pipeline(config)
    log = logging.getLogger("collector")
    cycle = 0
    statuses = {}
    while True:
        cycle += 1
        started = time.monotonic()
        log.info("=== cycle %d ===", cycle)
        statuses = pipeline.run_cycle()
        log.info("cycle %d done in %.1fs: %s", cycle, time.monotonic() - started, statuses)
        if not args.loop or _stop or (args.max_cycles and cycle >= args.max_cycles):
            break
        wake = started + args.interval
        while not _stop and time.monotonic() < wake:  # interruptible sleep
            time.sleep(min(1.0, wake - time.monotonic()))
        if _stop:
            break
    pipeline.store.close()
    return 0 if all(s == "ok" for s in statuses.values()) else 1


def cmd_report(config, args):
    store = Store(config.get("db", "collector.db"))
    since = time.time() - args.hours * 3600
    runs, anomalies = store.summary(since)
    if args.json:
        print(json.dumps({"runs": runs, "anomalies": anomalies}, indent=2))
        return 0
    print("Runs in the last %gh:" % args.hours)
    print("  %-20s %-9s %5s %8s %8s" % ("job", "status", "runs", "attempts", "records"))
    for job, status, n, attempts, recs in runs:
        print("  %-20s %-9s %5d %8d %8d" % (job, status, n, attempts or 0, recs or 0))
    print("\nLatest anomalies (max 50):")
    for job, kind, sev, key, detail, created in anomalies:
        ts = datetime.datetime.fromtimestamp(created).strftime("%m-%d %H:%M:%S")
        print("  %s %-6s %-12s %-17s %-10s %s" % (ts, sev, job, kind, key or "-", detail))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="collector")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="collect data")
    r.add_argument("-c", "--config", required=True)
    r.add_argument("--loop", action="store_true", help="keep running until stopped")
    r.add_argument("--interval", type=float, default=300, help="seconds between cycle starts")
    r.add_argument("--max-cycles", type=int, default=0)
    rep = sub.add_parser("report", help="summarize runs and anomalies")
    rep.add_argument("-c", "--config", required=True)
    rep.add_argument("--hours", type=float, default=24)
    rep.add_argument("--json", action="store_true")
    args = p.parse_args(argv)

    with open(args.config, encoding="utf-8") as f:
        config = json.load(f)
    _setup_logging(config)
    return {"run": cmd_run, "report": cmd_report}[args.cmd](config, args)


if __name__ == "__main__":
    sys.exit(main())
