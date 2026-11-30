from datetime import datetime
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'pipeline'))
from mac_schedule import refresh_due
from install_mac_schedule import definition


class MacScheduleTests(unittest.TestCase):
    def due(self, timestamps, current):
        return refresh_due(*timestamps, current=datetime.fromisoformat(current))

    def test_login_after_missed_run_catches_up(self):
        old = ['2026-11-20T16:34:24Z'] * 3
        self.assertTrue(self.due(old, '2026-11-30T09:35:00-10:00'))

    def test_successful_daily_run_is_not_repeated_on_login(self):
        today = ['2026-11-30T16:34:24Z'] * 3
        self.assertFalse(self.due(today, '2026-11-30T09:35:00-10:00'))

    def test_early_login_preserves_six_am_schedule(self):
        yesterday = ['2026-11-29T16:34:24Z'] * 3
        self.assertFalse(self.due(yesterday, '2026-11-30T05:59:00-10:00'))
        self.assertTrue(self.due(yesterday, '2026-11-30T06:00:00-10:00'))

    def test_new_publication_of_old_data_does_not_skip_refresh(self):
        dates = ['2026-11-30T18:00:00Z', '2026-11-20T16:20:00Z', '2026-11-20T16:30:00Z']
        self.assertTrue(self.due(dates, '2026-11-30T09:35:00-10:00'))

    def test_missing_invalid_or_future_timestamp_requests_refresh(self):
        for value in (None, 'invalid', '2026-11-30T18:00:00', '2026-12-01T18:00:00Z'):
            self.assertTrue(self.due([value] * 3, '2026-11-30T09:35:00-10:00'))

    def test_github_schedule_runs_at_login_and_six_am(self):
        job = definition('github')
        self.assertTrue(job['RunAtLoad'])
        self.assertEqual(job['StartCalendarInterval'], {'Hour': 6, 'Minute': 0})
        self.assertIn('--scheduled', job['ProgramArguments'])


if __name__ == '__main__':
    unittest.main()
