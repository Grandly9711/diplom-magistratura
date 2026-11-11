#!/usr/bin/env python3
"""Run the local contour's bounded renewal check on Moscow calendar slots."""

import datetime as dt
import json
from pathlib import Path
import signal
import subprocess
import sys
import threading
from zoneinfo import ZoneInfo

MOSCOW = ZoneInfo('Europe/Moscow')
CHECK = Path(__file__).resolve().with_name('rotate-local-tls.py')
CHECK_LIMIT = 240


def next_slot(now):
    """Select the first future 00:00, 06:00, 12:00 or 18:00 Moscow slot."""
    here = now.astimezone(MOSCOW)
    midnight = here.replace(hour=0, minute=0, second=0, microsecond=0)
    return midnight + dt.timedelta(hours=6 * (here.hour // 6 + 1))


def check_once():
    argv = [sys.executable, '-I', '-B', str(CHECK), 'check', '--days', '30', '--renew-before-days', '7']
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=CHECK_LIMIT)
    except subprocess.TimeoutExpired:
        return dict(Event='failed', Diagnostic='renewal check timed out')
    if p.returncode != 0:
        return dict(Event='failed', ExitCode=p.returncode, Diagnostic=p.stderr[-4000:])
    try:
        result = json.loads(p.stdout)
        if result['Action'] not in ('current', 'renewed', 'deferred-live-delivery'):
            raise ValueError('unexpected renewal action')
    except (ValueError, KeyError, TypeError):
        return dict(Event='failed', Diagnostic='invalid renewal result')
    return dict(Event='checked', Result=result)


def main():
    stop = threading.Event()

    def stopping(_signum, _frame):
        stop.set()

    signal.signal(signal.SIGTERM, stopping)
    signal.signal(signal.SIGINT, stopping)
    scheduled = dt.datetime.now(MOSCOW)
    while not stop.is_set():
        remaining = (scheduled - dt.datetime.now(MOSCOW)).total_seconds()
        if remaining > 0:
            stop.wait(min(remaining, 60))
            continue
        record = check_once()
        scheduled = next_slot(dt.datetime.now(MOSCOW))
        record['NextCheck'] = scheduled.isoformat(timespec='seconds')
        print(json.dumps(record, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
