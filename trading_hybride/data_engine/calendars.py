"""Calendriers et horodatage (section 3.2).

Chaque bougie porte trois instants UTC :
- `ouverture_a` : début de la bougie ;
- `cloture_a`   : fin de la bougie (séance NYSE réelle : demi-séances et heure d'été incluses) ;
- `disponible_a`: instant à partir duquel le backtest a le droit de l'utiliser (`cloture_a` + délai configuré).
En direct, on attendra la confirmation de clôture par l'API (phase 3), pas un délai fixe.
"""

from __future__ import annotations

import functools

import exchange_calendars as xcals
import pandas as pd

DUREE_4H = pd.Timedelta(hours=4)


@functools.cache
def xnys() -> xcals.ExchangeCalendar:
    return xcals.get_calendar("XNYS", start="1990-01-02")


def seances_nyse(debut: pd.Timestamp, fin: pd.Timestamp) -> pd.DatetimeIndex:
    """Séances NYSE (dates naïves) entre deux dates incluses."""
    return pd.DatetimeIndex(xnys().sessions_in_range(debut.normalize(), fin.normalize()))


def horodater_etf(df: pd.DataFrame, delai_minutes: int) -> pd.DataFrame:
    """Ajoute ouverture_a / cloture_a / disponible_a (UTC) à une série indexée par date de séance.

    Les lignes dont la date n'est pas une séance NYSE gardent NaT (le contrôle HORS_CALENDRIER les signale).
    """
    cal = xnys()
    out = df.copy()
    seances = out.index
    valides = seances.isin(cal.sessions)
    ouv = pd.Series(pd.NaT, index=seances, dtype="datetime64[ns, UTC]")
    clo = pd.Series(pd.NaT, index=seances, dtype="datetime64[ns, UTC]")
    if valides.any():
        s = seances[valides]
        ouv[valides] = cal.schedule.loc[s, "open"].to_numpy()
        clo[valides] = cal.schedule.loc[s, "close"].to_numpy()
    out["ouverture_a"] = ouv.to_numpy()
    out["cloture_a"] = clo.to_numpy()
    out["disponible_a"] = out["cloture_a"] + pd.Timedelta(minutes=delai_minutes)
    return out


def horodater_crypto(df: pd.DataFrame, duree: pd.Timedelta, delai_minutes: int) -> pd.DataFrame:
    """Série indexée par `ouverture_a` UTC -> ajoute cloture_a et disponible_a."""
    out = df.copy()
    out["ouverture_a"] = out.index
    out["cloture_a"] = out.index + duree
    out["disponible_a"] = out["cloture_a"] + pd.Timedelta(minutes=delai_minutes)
    return out


def grille_crypto(debut: pd.Timestamp, fin: pd.Timestamp, duree: pd.Timedelta = DUREE_4H) -> pd.DatetimeIndex:
    """Grille UTC continue attendue (crypto : marché 24/7) alignée sur minuit UTC."""
    return pd.date_range(debut.floor(duree), fin.floor(duree), freq=duree, tz="UTC", name="ouverture_a")
