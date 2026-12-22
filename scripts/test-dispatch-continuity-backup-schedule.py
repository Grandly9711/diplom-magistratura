#!/usr/bin/env python3
"""Check the calendar and fail-closed result handling of the registry backup timer."""

import datetime as dt
import json
from pathlib import Path
import runpy
import subprocess
import unittest
from unittest.mock import patch

PROFILE = Path(__file__).resolve().parent / 'docker-delivery'
timer = runpy.run_path(str(PROFILE / 'dispatch-continuity-backup-loop.py'))
due_slot, next_attempt, archive_once = (timer[name] for name in ('due_slot', 'next_attempt', 'archive_once'))
MOSCOW = timer['MOSCOW']


class BackupScheduleTests(unittest.TestCase):
    """Check the backup scheduler's daily slot and retry behavior at explicit clock
    boundaries.

    A late or failed attempt must leave the next calendar slot calculable from the
    configured schedule.
    """
    def test_moscow_midnight_utc_is_the_new_slot(self):
        slot = dt.datetime(2026, 11, 12, 3, tzinfo=MOSCOW)
        self.assertEqual(due_slot(slot.astimezone(dt.timezone.utc)), slot)
        self.assertEqual(due_slot(slot - dt.timedelta(seconds=1)), slot - dt.timedelta(days=1))
        self.assertEqual(next_attempt(slot, slot, 'archived'), slot + dt.timedelta(days=1))

    def test_late_result_keeps_the_following_slot_due(self):
        slot = dt.datetime(2026, 11, 12, 3, tzinfo=MOSCOW)
        following = slot + dt.timedelta(days=1)
        now = following + dt.timedelta(seconds=1)
        self.assertEqual(next_attempt(now, slot, 'archived'), following)
        self.assertEqual(next_attempt(now, slot, 'failed'), following)

    def test_retry_does_not_displace_calendar_slot(self):
        slot = dt.datetime(2026, 11, 12, 3, tzinfo=MOSCOW)
        now = slot + dt.timedelta(hours=1)
        self.assertEqual(next_attempt(now, slot, 'failed'), now + dt.timedelta(minutes=15))
        now = slot + dt.timedelta(days=1, seconds=-1)
        self.assertEqual(next_attempt(now, slot, 'failed'), now + dt.timedelta(seconds=1))

    def test_child_failure_cannot_be_reported_as_archived(self):
        day = dt.date(2026, 11, 12)
        good = dict(Event='archived', Slot=day.isoformat(), Package='scheduled/backup',
                    Receipt=dict(backup_id='backup', archive_digest='digest'))
        for code, output, event in (
            (0, good, 'archived'),
            (0, dict(good, Event='already-archived'), 'already-archived'),
            (1, good, 'failed'),
            (0, dict(good, Receipt={}), 'failed'),
            (0, dict(good, Slot='2026-11-11'), 'failed'),
        ):
            with self.subTest(code=code, output=output):
                result = subprocess.CompletedProcess([], code, json.dumps(output), 'worker diagnostic')
                with patch.object(subprocess, 'run', return_value=result):
                    self.assertEqual(archive_once(day)['Event'], event)
        with patch.object(subprocess, 'run', side_effect=subprocess.TimeoutExpired([], 240)):
            self.assertEqual(archive_once(day)['Event'], 'failed')


if __name__ == '__main__':
    unittest.main()
