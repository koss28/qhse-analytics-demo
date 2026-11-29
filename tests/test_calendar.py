"""Tests du calendrier de production (qhse.generate.calendar)."""

import datetime as dt

import pandas as pd
import pytest

from qhse.config import load_plant_config
from qhse.generate.calendar import shift_window, working_days


@pytest.fixture(scope="module")
def days():
    """Jours ouvrés 2024-2025, calculés une seule fois."""
    return working_days("2024-01-01", 2)


# --- working_days -----------------------------------------------------------


def test_returns_datetimeindex(days):
    assert isinstance(days, pd.DatetimeIndex)
    assert days.name == "date"


def test_count_two_years(days):
    # 523 jours de semaine - 20 fériés tombant en semaine = 503
    assert len(days) == 503


def test_count_one_year():
    # 2025 : 261 jours de semaine - 10 fériés en semaine = 251
    assert len(working_days("2025-01-01", 1)) == 251


def test_first_and_last_day(days):
    assert days[0].date() == dt.date(2024, 1, 2)  # le 1er janvier est férié
    assert days[-1].date() == dt.date(2025, 12, 31)


def test_end_is_excluded():
    # 2024-03-04 + 1 an = mardi 2025-03-04 (jour ouvré) : il ne doit PAS être inclus
    days = working_days("2024-03-04", 1)
    assert days[-1].date() == dt.date(2025, 3, 3)


def test_no_weekend(days):
    assert (days.day_of_week < 5).all()


@pytest.mark.parametrize(
    "holiday",
    ["2024-05-01", "2024-05-20", "2024-12-25", "2025-07-14", "2025-11-11"],
)
def test_no_french_holiday(days, holiday):
    assert dt.date.fromisoformat(holiday) not in set(days.date)


def test_timezone_and_midnight(days):
    assert str(days.tz) == "Europe/Paris"
    assert (days.hour == 0).all() and (days.minute == 0).all()


def test_sorted_and_unique(days):
    assert days.is_monotonic_increasing
    assert days.is_unique


def test_accepts_date_from_config():
    cfg = load_plant_config()
    days = working_days(cfg["period"]["start"], cfg["period"]["years"])
    assert len(days) == 503


# --- shift_window -----------------------------------------------------------

HOURS = load_plant_config()["shifts"]["hours"]


def test_shift_window_matin():
    start, end = shift_window(pd.Timestamp("2024-03-04"), "matin", HOURS)
    assert start == pd.Timestamp("2024-03-04 05:00", tz="Europe/Paris")
    assert end == pd.Timestamp("2024-03-04 13:00", tz="Europe/Paris")


def test_shift_window_journee_lasts_8_hours():
    start, end = shift_window(pd.Timestamp("2024-06-10"), "journee", HOURS)
    assert end - start == pd.Timedelta(hours=8)


def test_shift_window_summer_time():
    # Lundi 1er avril 2024 : lendemain du passage à l'heure d'été -> UTC+2
    start, _ = shift_window(pd.Timestamp("2024-04-01"), "matin", HOURS)
    assert start.utcoffset() == pd.Timedelta(hours=2)
