"""Seconde source indépendante pour les ETF : Tiingo (décision D1, porte 1).

API : GET https://api.tiingo.com/tiingo/daily/<SYM>/prices?startDate=...&format=json
Authentification : en-tête `Authorization: Token <clé>`. Dans l'environnement cloud, la clé est enregistrée
comme secret réseau : le proxy l'ajoute lui-même, le code n'en voit jamais la valeur. En local, la variable
d'environnement TIINGO_API_KEY est utilisée si elle existe. La clé n'est jamais écrite dans un fichier,
un journal ou le manifeste.

Champs utilisés : `close` (prix brut, non ajusté), `divCash` (dividende brut à la date ex),
`splitFactor` (ratio du split à cette date, 1 sinon).
"""

from __future__ import annotations

import datetime as dt
import json
import os

import pandas as pd
import requests

from data_engine.store import RawStore

SOURCE = "tiingo"
URL = "https://api.tiingo.com/tiingo/daily/{sym}/prices?startDate={debut}&endDate={fin}&format=json"


class CleAbsente(RuntimeError):
    """Tiingo a refusé la requête faute de clé valide (401/403)."""


def telecharger_tiingo(store: RawStore, symbole: str, debut: dt.date, maintenant: dt.datetime | None = None,
                       session: requests.Session | None = None) -> tuple[str, bytes]:
    maintenant = maintenant or dt.datetime.now(dt.UTC)
    url = URL.format(sym=symbole, debut=debut.isoformat(), fin=maintenant.date().isoformat())
    en_tetes = {"Content-Type": "application/json"}
    cle = os.environ.get("TIINGO_API_KEY")
    if cle:
        en_tetes["Authorization"] = f"Token {cle}"
    r = (session or requests).get(url, headers=en_tetes, timeout=120)
    if r.status_code in (401, 403):
        raise CleAbsente(f"Tiingo HTTP {r.status_code} : clé absente ou invalide")
    r.raise_for_status()
    contenu = r.content
    parse_tiingo(contenu)  # refuse une réponse vide ou invalide avant de la stocker
    relatif = f"{symbole}/{maintenant.strftime('%Y%m%dT%H%M%SZ')}.json"
    store.ecrire(SOURCE, relatif, contenu, url, maintenant)
    return relatif, contenu


def parse_tiingo(contenu: bytes) -> pd.DataFrame:
    """JSON Tiingo -> DataFrame indexé par date de séance : close (ajusté des splits), dividend (idem)."""
    doc = json.loads(contenu)
    if not isinstance(doc, list) or not doc:
        raise ValueError(f"réponse Tiingo invalide : {str(doc)[:200]}")
    df = pd.DataFrame(doc)
    manquantes = {"date", "close", "divCash", "splitFactor"} - set(df.columns)
    if manquantes:
        raise ValueError(f"réponse Tiingo sans les champs {sorted(manquantes)}")
    idx = pd.DatetimeIndex(pd.to_datetime(df["date"], utc=True).dt.tz_localize(None).dt.normalize(), name="seance")
    brut = pd.DataFrame({"close": df["close"].astype(float).to_numpy(),
                         "dividend": df["divCash"].astype(float).to_numpy(),
                         "split": df["splitFactor"].astype(float).to_numpy()}, index=idx).sort_index()
    # Ajustement des splits vers l'arrière (convention de Yahoo `close`) : un prix antérieur à un split
    # de ratio s est divisé par s ; les dividendes aussi.
    facteur = brut["split"][::-1].cumprod()[::-1].shift(-1).fillna(1.0)
    return pd.DataFrame({"close": brut["close"] / facteur, "dividend": brut["dividend"] / facteur}, index=brut.index)
