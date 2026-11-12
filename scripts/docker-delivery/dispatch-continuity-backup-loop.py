#!/usr/bin/env python3
"""Run registry backup in the enrolled local Docker contour on Moscow calendar slots."""

import datetime as dt
import json
from pathlib import Path
import signal
import subprocess
import sys
import threading
from zoneinfo import ZoneInfo

MOSCOW = ZoneInfo('Europe/Moscow')
BACKUP = Path(__file__).resolve().with_name('dispatch-continuity-backup.py')
BACKUP_LIMIT = 240
RETRY_DELAY = dt.timedelta(minutes=15)


def due_slot(now):
    """Choose the most recent 03:00 Moscow slot, including a missed slot at startup."""
    local = now.astimezone(MOSCOW)
    today = local.replace(hour=3, minute=0, second=0, microsecond=0)
    return today if local >= today else today - dt.timedelta(days=1)


def next_attempt(now, attempted_slot, event):
    """Keep the next calendar slot and retry a failed backup within fifteen minutes."""
    next_slot = attempted_slot + dt.timedelta(days=1)
    return min(now + RETRY_DELAY, next_slot) if event == 'failed' else next_slot


def archive_once(day):
    """Accept the worker's verified receipt only after a successful, bounded invocation."""
    argv = [sys.executable, '-I', '-B', str(BACKUP), '--slot', day.isoformat()]
    try:
        process = subprocess.run(argv, capture_output=True, text=True, timeout=BACKUP_LIMIT)
    except subprocess.TimeoutExpired:
        return dict(Event='failed', Slot=day.isoformat(), Diagnostic='registry backup timed out')
    if process.returncode != 0:
        return dict(Event='failed', Slot=day.isoformat(), ExitCode=process.returncode,
                    Diagnostic=process.stderr[-3000:])
    try:
        result = json.loads(process.stdout)
        if (result['Event'] not in ('archived', 'already-archived') or result['Slot'] != day.isoformat()
                or not result['Package'] or not result['Receipt']['backup_id']
                or not result['Receipt']['archive_digest']):
            raise ValueError('unexpected registry backup result')
    except (ValueError, KeyError, TypeError):
        return dict(Event='failed', Slot=day.isoformat(), Diagnostic='invalid registry backup result')
    return result


def main():
    stop = threading.Event()

    def stopping(_signum, _frame):
        stop.set()

    signal.signal(signal.SIGTERM, stopping)
    signal.signal(signal.SIGINT, stopping)
    scheduled = dt.datetime.now(MOSCOW)
    while not stop.is_set():
        now = dt.datetime.now(MOSCOW)
        remaining = (scheduled - now).total_seconds()
        if remaining > 0:
            stop.wait(min(remaining, 60))
            continue
        slot = due_slot(now)
        record = archive_once(slot.date())
        scheduled = next_attempt(dt.datetime.now(MOSCOW), slot, record['Event'])
        record['NextBackup'] = scheduled.isoformat(timespec='seconds')
        print(json.dumps(record, ensure_ascii=False), flush=True)


if __name__ == '__main__':
    main()
