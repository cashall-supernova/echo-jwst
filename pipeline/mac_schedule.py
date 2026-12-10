"""Determine whether the most recent 06:00 Hawaii refresh is still due."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

HAWAII = ZoneInfo('Pacific/Honolulu')


def refresh_due(published_at, imaging_at, spectra_at, current=None, spectra_checked_at=None):
    current = current or datetime.now(HAWAII)
    current = current.astimezone(HAWAII)
    due = current.replace(hour=6, minute=0, second=0, microsecond=0)
    if current < due:
        due -= timedelta(days=1)
    try:
        # A verified spectral fallback counts as today's completed attempt,
        # while the site still displays the older spectral data timestamp.
        # Retry failed overall runs hourly without repeating a successful
        # imaging publication all day during a spectral archive outage.
        spectra_at = spectra_checked_at or spectra_at
        timestamps = [datetime.fromisoformat(value.replace('Z', '+00:00'))
                      for value in (published_at, imaging_at, spectra_at)]
        return any(value.tzinfo is None or value < due or value > current
                   for value in timestamps)
    except (AttributeError, TypeError, ValueError):
        return True
