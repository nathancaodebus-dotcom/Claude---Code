"""Règle du panier crypto à date fixe (décision P11, porte 0).

Top `taille` des paires */USDT spot Binance par volume moyen en USDT sur les `fenetre_jours` jours qui
précèdent `date_reference`, hors BTC, stablecoins/monnaies fiat et jetons à levier.
Calculé à partir des archives journalières (paires retirées depuis incluses). Le résultat est une
PROPOSITION : la liste n'est gelée qu'après validation écrite.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class RegleUnivers:
    date_reference: dt.date
    fenetre_jours: int
    taille: int
    quote: str
    exclus_symboles_base: tuple[str, ...]
    stablecoins: tuple[str, ...]
    suffixes_levier: tuple[str, ...]

    def base(self, symbole: str) -> str | None:
        return symbole[: -len(self.quote)] if symbole.endswith(self.quote) and len(symbole) > len(self.quote) else None

    def motif_exclusion(self, symbole: str) -> str | None:
        b = self.base(symbole)
        if b is None:
            return f"pas une paire {self.quote}"
        if b in self.exclus_symboles_base:
            return "actif exclu (tradé)"
        if b in self.stablecoins:
            return "stablecoin / monnaie fiat"
        if any(b.endswith(s) and len(b) > len(s) for s in self.suffixes_levier):
            return "jeton à levier"
        return None

    def fenetre(self) -> tuple[pd.Timestamp, pd.Timestamp]:
        fin = pd.Timestamp(self.date_reference, tz="UTC")
        return fin - pd.Timedelta(days=self.fenetre_jours), fin


def classer(volumes_journaliers: dict[str, pd.Series], regle: RegleUnivers) -> pd.DataFrame:
    """volumes_journaliers : {symbole: série de quote_volume journalier indexée UTC}.

    Retourne un tableau trié : symbole, volume_moyen, jours, motif_exclusion, retenu.
    Une paire doit avoir au moins 80 % des jours de la fenêtre pour être classée (cotée pendant la fenêtre).
    """
    debut, fin = regle.fenetre()
    lignes = []
    for sym, v in volumes_journaliers.items():
        w = v[(v.index >= debut) & (v.index < fin)]
        motif = regle.motif_exclusion(sym)
        if motif is None and len(w) < 0.8 * regle.fenetre_jours:
            motif = f"historique insuffisant dans la fenêtre ({len(w)} j)"
        lignes.append({"symbole": sym, "volume_moyen_usdt": float(w.mean()) if len(w) else 0.0,
                       "jours": len(w), "motif_exclusion": motif or ""})
    tab = pd.DataFrame(lignes).sort_values(["volume_moyen_usdt", "symbole"], ascending=[False, True])
    eligibles = tab["motif_exclusion"] == ""
    rang = eligibles.cumsum()
    tab["retenu"] = eligibles & (rang <= regle.taille)
    return tab.reset_index(drop=True)
