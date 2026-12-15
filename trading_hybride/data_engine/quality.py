"""Contrôles automatiques de qualité (section 3.2).

Une anomalie non résolue bloque les nouvelles entrées sur l'actif. Les résolutions sont écrites à la main
dans `data/anomalies_resolues.yaml` (versionné) : aucune correction silencieuse. Les données brutes ne sont
jamais modifiées ; une résolution dit seulement « examinée, la donnée est conforme à la réalité » (ACCEPTEE)
ou « la bougie est exclue des données transformées » (EXCLUE).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
import yaml

TypeAnomalie = Literal[
    "DOUBLON", "NON_TRIE", "PRIX_NUL", "OHLC_INCOHERENT", "ECART_ABERRANT", "GAP_OUVERTURE", "MECHE_ABERRANTE",
    "VOLUME_NUL", "TROU", "HORS_CALENDRIER", "BOUGIE_INCOMPLETE",
]
# Une bougie incomplète est toujours retirée automatiquement : information, pas blocage.
TYPES_INFORMATIFS: frozenset[str] = frozenset({"BOUGIE_INCOMPLETE"})


@dataclass(frozen=True)
class Anomalie:
    actif: str
    type: str
    debut: pd.Timestamp
    fin: pd.Timestamp
    detail: str


@dataclass(frozen=True)
class Resolution:
    actif: str
    type: str
    debut: pd.Timestamp
    fin: pd.Timestamp
    decision: Literal["ACCEPTEE", "EXCLUE"]
    justification: str

    def couvre(self, a: Anomalie) -> bool:
        return (self.actif in (a.actif, "*") and self.type == a.type
                and self.debut <= a.debut and a.fin <= self.fin)


def _ts(v: object) -> pd.Timestamp:
    t = pd.Timestamp(v)  # type: ignore[arg-type]
    return t.tz_localize("UTC") if t.tzinfo is None else t.tz_convert("UTC")


def charger_resolutions(chemin: Path) -> list[Resolution]:
    if not chemin.exists():
        return []
    brut = yaml.safe_load(chemin.read_text(encoding="utf-8")) or []
    res = []
    for r in brut:
        if not r.get("justification"):
            raise ValueError(f"résolution sans justification : {r}")
        res.append(Resolution(r["actif"], r["type"], _ts(r["debut"]), _ts(r["fin"]), r["decision"],
                              r["justification"]))
    return res


def _plages(index: pd.DatetimeIndex, pas: pd.Timedelta | None) -> list[tuple[pd.Timestamp, pd.Timestamp, int]]:
    """Regroupe des horodatages consécutifs (écart == pas) en plages (début, fin, nombre)."""
    if len(index) == 0:
        return []
    idx = index.sort_values()
    if pas is None:
        return [(t, t, 1) for t in idx]
    ruptures = np.flatnonzero((idx[1:] - idx[:-1]) != pas) + 1
    return [(g[0], g[-1], len(g)) for g in np.split(idx, ruptures)]


def controler(actif: str, df: pd.DataFrame, attendu: pd.DatetimeIndex, *, seuil_ecart: float,
              seuil_gap: float, seuil_meche: float = float("inf"), instant_reference: pd.Timestamp, pas: pd.Timedelta | None) -> list[Anomalie]:
    """Contrôle une série OHLCV horodatée (colonnes open/high/low/close/volume/cloture_a, index = clé de bougie).

    `attendu` : index des bougies que le calendrier prévoit. `pas` : durée entre deux bougies (None pour les ETF,
    dont les trous sont listés séance par séance).
    """
    A: list[Anomalie] = []

    def add(t: str, d: pd.Timestamp, f: pd.Timestamp, detail: str) -> None:
        A.append(Anomalie(actif, t, _ts(d), _ts(f), detail))

    idx = df.index
    if not idx.is_monotonic_increasing:
        add("NON_TRIE", idx.min(), idx.max(), "index non trié")
    for t in idx[idx.duplicated()].unique():
        add("DOUBLON", t, t, f"{int((idx == t).sum())} lignes")

    d = df[~idx.duplicated(keep="first")].sort_index()
    ohlc = d[["open", "high", "low", "close"]]
    for t in d.index[(ohlc.isna() | (ohlc <= 0)).any(axis=1)]:
        add("PRIX_NUL", t, t, "prix nul, négatif ou manquant")
    tol = 1e-9 * d["close"].abs()
    incoh = ((d["high"] + tol < d[["open", "close"]].max(axis=1)) | (d["low"] - tol > d[["open", "close"]].min(axis=1))
             | (d["high"] + tol < d["low"]))
    for t in d.index[incoh]:
        o, h, lo, c = (float(d.at[t, k]) for k in ("open", "high", "low", "close"))
        add("OHLC_INCOHERENT", t, t, f"O={o} H={h} L={lo} C={c}")

    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.log(d["close"] / d["close"].shift(1))
        g = np.log(d["open"] / d["close"].shift(1))
    for t in d.index[r.abs() > seuil_ecart]:
        add("ECART_ABERRANT", t, t, f"log-rendement clôture {r[t]:+.3f}")
    for t in d.index[g.abs() > seuil_gap]:
        add("GAP_OUVERTURE", t, t, f"log-écart ouverture/clôture précédente {g[t]:+.3f}")
    with np.errstate(divide="ignore", invalid="ignore"):
        mb = np.log(d["low"] / d[["open", "close"]].min(axis=1))
        mh = np.log(d["high"] / d[["open", "close"]].max(axis=1))
    for t in d.index[(mb.abs() > seuil_meche) | (mh.abs() > seuil_meche)]:
        add("MECHE_ABERRANTE", t, t, f"mèche basse {mb[t]:+.3f}, haute {mh[t]:+.3f} (log)")
    vol = d["volume"]
    for debut, fin, n in _plages(d.index[(vol.isna()) | (vol <= 0)], pas):
        add("VOLUME_NUL", debut, fin, f"{n} bougie(s) sans volume")

    manquants = attendu.difference(d.index)
    for debut, fin, n in _plages(manquants, pas):
        add("TROU", debut, fin, f"{n} bougie(s) manquante(s)")
    for debut, fin, n in _plages(d.index.difference(attendu), pas):
        add("HORS_CALENDRIER", debut, fin, f"{n} bougie(s) hors calendrier")

    if "cloture_a" in d:
        for t in d.index[d["cloture_a"] > instant_reference]:
            add("BOUGIE_INCOMPLETE", t, t, "clôture postérieure à l'instant du téléchargement : retirée")
    return A


def non_resolues(anomalies: list[Anomalie], resolutions: list[Resolution]) -> list[Anomalie]:
    return [a for a in anomalies
            if a.type not in TYPES_INFORMATIFS and not any(r.couvre(a) for r in resolutions)]


def exclusions(anomalies: list[Anomalie], resolutions: list[Resolution]) -> list[Anomalie]:
    """Anomalies couvertes par une résolution EXCLUE (bougies à retirer des données transformées)."""
    return [a for a in anomalies if any(r.couvre(a) and r.decision == "EXCLUE" for r in resolutions)]
