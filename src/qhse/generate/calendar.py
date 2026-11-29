"""Calendrier de production : jours ouvrés en France et horaires des équipes."""

import datetime as dt

import holidays
import pandas as pd

TIMEZONE = "Europe/Paris"


def working_days(
    start: dt.date | str | pd.Timestamp,
    years: int,
    tz: str = TIMEZONE,
) -> pd.DatetimeIndex:
    """Renvoie les jours ouvrés de l'usine sur la période.

    Jour ouvré = du lundi au vendredi, hors jours fériés français
    (bibliothèque `holidays`, pays "FR").

    Entrée :
        start : premier jour de la période (inclus), ex. cfg["period"]["start"].
        years : nombre d'années ; la période s'arrête la veille de start + years ans
                (2024-01-01 + 2 ans -> dernier jour possible 2025-12-31).
        tz : fuseau horaire des dates renvoyées.

    Sortie :
        pd.DatetimeIndex trié, à minuit, avec le fuseau `tz`, nommé "date".

    Exemple :
        >>> days = working_days("2024-01-01", 2)
        >>> len(days)
        503
        >>> days[0]
        Timestamp('2024-01-02 00:00:00+0100', tz='Europe/Paris')
    """
    start = pd.Timestamp(start).tz_localize(tz)
    end = start + pd.DateOffset(years=years)
    days = pd.date_range(start=start, end=end, inclusive="left", freq="B", tz=tz)
    days_date = pd.Index(days.date)
    fr_holidays = holidays.France(years=range(start.year, end.year + 1))
    result = days[~days_date.isin(fr_holidays)]
    result.name = "date"
    return result


def shift_window(
    day: pd.Timestamp,
    shift: str,
    hours: dict[str, dict[str, str]],
    tz: str = TIMEZONE,
) -> tuple[pd.Timestamp, pd.Timestamp]:
    """Renvoie le début et la fin d'une équipe pour un jour donné.

    Entrée :
        day : le jour (seule la date compte, l'heure est ignorée).
        shift : "matin", "apres_midi" ou "journee".
        hours : cfg["shifts"]["hours"], ex. {"matin": {"start": "05:00", "end": "13:00"}}.
        tz : fuseau horaire.

    Sortie :
        (début, fin) : deux pd.Timestamp avec fuseau.

    Exemple :
        >>> hours = {"matin": {"start": "05:00", "end": "13:00"}}
        >>> shift_window(pd.Timestamp("2024-03-04"), "matin", hours)
        (Timestamp('2024-03-04 05:00:00+0100', tz='Europe/Paris'),
         Timestamp('2024-03-04 13:00:00+0100', tz='Europe/Paris'))
    """
    date_str = day.strftime("%Y-%m-%d")
    # On construit "AAAA-MM-JJ HH:MM" puis on localise : l'heure d'été est gérée
    # par pandas (pas d'addition de durées depuis minuit, fausse les jours de changement d'heure).
    start = pd.Timestamp(f"{date_str} {hours[shift]['start']}", tz=tz)
    end = pd.Timestamp(f"{date_str} {hours[shift]['end']}", tz=tz)
    return start, end
