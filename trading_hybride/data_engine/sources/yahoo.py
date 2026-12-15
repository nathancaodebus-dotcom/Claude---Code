"""Séries journalières Yahoo Finance (API chart v8), stockées brutes en JSON (section 3.1).

Ce que contient la réponse :
- `open/high/low/close` : ajustés des SPLITS seulement (pas des dividendes) ;
- `adjclose` : ajusté des splits ET des dividendes bruts (non utilisé pour le rendement total, voir P8) ;
- `events.dividends` / `events.splits` : montants ajustés des splits, datés à l'ouverture de la séance ex-date.

Chaque téléchargement est un instantané daté (Yahoo peut réviser l'historique) : on ne l'écrase jamais.
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Any

import pandas as pd

from data_engine.sources.http import telecharger
from data_engine.store import RawStore

SOURCE = "yahoo"


def _nom_fichier(symbole: str) -> str:
    return symbole.replace("^", "IDX_").replace("=", "_").replace("/", "_")


class Yahoo:
    def __init__(self, store: RawStore, chart_url: str, user_agent: str) -> None:
        self.store = store
        self.chart_url = chart_url.rstrip("/")
        self.user_agent = user_agent

    def instantane(self, symbole: str, maintenant: dt.datetime | None = None) -> tuple[str, bytes]:
        """Télécharge tout l'historique journalier et l'enregistre comme instantané immuable."""
        maintenant = maintenant or dt.datetime.now(dt.UTC)
        fin = int(maintenant.timestamp())
        url = (f"{self.chart_url}/{symbole}?period1=0&period2={fin}&interval=1d"
               f"&events=div%2Csplits&includeAdjustedClose=true")
        contenu = telecharger(url, user_agent=self.user_agent)
        parse_chart(contenu)  # refuse une réponse vide ou en erreur avant de la stocker
        relatif = f"{_nom_fichier(symbole)}/{maintenant.strftime('%Y%m%dT%H%M%SZ')}.json"
        self.store.ecrire(SOURCE, relatif, contenu, url, maintenant)
        return relatif, contenu

    def dernier_instantane(self, symbole: str) -> bytes:
        dossier = self.store.chemin(SOURCE, _nom_fichier(symbole))
        fichiers = sorted(dossier.glob("*.json"))
        if not fichiers:
            raise FileNotFoundError(f"aucun instantané Yahoo pour {symbole}")
        return fichiers[-1].read_bytes()

    def instantanes(self, symbole: str) -> list[bytes]:
        dossier = self.store.chemin(SOURCE, _nom_fichier(symbole))
        return [f.read_bytes() for f in sorted(dossier.glob("*.json"))]


def parse_chart(contenu: bytes) -> tuple[pd.DataFrame, dict[str, Any]]:
    """JSON chart -> (DataFrame indexé par date de séance, meta).

    Colonnes : open, high, low, close (ajustés splits), adjclose, volume, dividend (montant ex-date, 0 sinon).
    """
    doc = json.loads(contenu)
    err = doc.get("chart", {}).get("error")
    res = doc.get("chart", {}).get("result")
    if err or not res:
        raise ValueError(f"réponse Yahoo invalide : {err}")
    r = res[0]
    meta = r["meta"]
    ts = r.get("timestamp") or []
    if not ts:
        raise ValueError(f"réponse Yahoo sans données pour {meta.get('symbol')}")
    tz = meta.get("exchangeTimezoneName", "America/New_York")
    q = r["indicators"]["quote"][0]
    adj = r["indicators"].get("adjclose", [{}])[0].get("adjclose", [None] * len(ts))
    dates = pd.to_datetime(ts, unit="s", utc=True).tz_convert(tz).normalize().tz_localize(None)
    df = pd.DataFrame(
        {"open": q["open"], "high": q["high"], "low": q["low"], "close": q["close"],
         "adjclose": adj, "volume": q["volume"]},
        index=pd.DatetimeIndex(dates, name="seance"),
    ).astype("float64")
    df["dividend"] = 0.0
    for ev in (r.get("events", {}).get("dividends") or {}).values():
        jour = pd.Timestamp(ev["date"], unit="s", tz="UTC").tz_convert(tz).normalize().tz_localize(None)
        if jour in df.index:
            df.loc[jour, "dividend"] += float(ev["amount"])
        else:
            meta.setdefault("_dividendes_hors_seance", []).append({"date": str(jour.date()), "amount": ev["amount"]})
    meta["_splits"] = [
        {"date": str(pd.Timestamp(ev["date"], unit="s").date()), "ratio": f"{ev['numerator']}:{ev['denominator']}"}
        for ev in (r.get("events", {}).get("splits") or {}).values()
    ]
    return df, meta
