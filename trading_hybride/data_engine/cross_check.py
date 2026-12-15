"""Contrôle croisé d'un ETF entre deux sources (porte 1, critère 4).

Critère écrit à l'avance : l'écart de rendement total annuel (dividendes bruts réinvestis, sans retenue,
pour comparer des sources et non une fiscalité) doit rester inférieur à `ecart_annuel_max_points` chaque
année, sinon l'écart doit être expliqué. On publie aussi : séances présentes d'un seul côté, écart
médian et maximal des clôtures, dividendes différents (date ou montant).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from data_engine.total_return import indice_rendement_total, rendements_annuels


@dataclass(frozen=True)
class ResultatControle:
    annuel: pd.DataFrame            # rendement_a, rendement_b, ecart_points, conforme
    seances_seulement_a: list[str]
    seances_seulement_b: list[str]
    ecart_cloture_median: float     # écart relatif
    ecart_cloture_max: float
    date_ecart_cloture_max: str
    dividendes_differents: pd.DataFrame
    seuil_points: float

    @property
    def conforme(self) -> bool:
        return bool(self.annuel["conforme"].all())


def comparer(a: pd.DataFrame, b: pd.DataFrame, seuil_points: float, tolerance_dividende: float = 0.005) -> ResultatControle:
    """a, b : DataFrames indexés par séance, colonnes close (ajustée des splits) et dividend."""
    commun = a.index.intersection(b.index)
    if len(commun) < 2:
        raise ValueError("pas assez de séances communes")
    ca, cb = a.loc[commun], b.loc[commun]
    ra = rendements_annuels(indice_rendement_total(ca["close"], ca["dividend"], 0.0))
    rb = rendements_annuels(indice_rendement_total(cb["close"], cb["dividend"], 0.0))
    annuel = pd.DataFrame({"rendement_a": ra, "rendement_b": rb})
    annuel["ecart_points"] = (annuel["rendement_a"] - annuel["rendement_b"]) * 100
    annuel["conforme"] = annuel["ecart_points"].abs() < seuil_points
    ecart = (ca["close"] / cb["close"] - 1).abs()
    da, db = ca["dividend"], cb["dividend"]
    diff = (da - db).abs() > tolerance_dividende * np.maximum(da.abs(), db.abs()).clip(lower=1e-9)
    diff &= (da > 0) | (db > 0)
    return ResultatControle(
        annuel=annuel,
        seances_seulement_a=[str(t.date()) for t in a.index.difference(b.index)],
        seances_seulement_b=[str(t.date()) for t in b.index.difference(a.index)],
        ecart_cloture_median=float(ecart.median()),
        ecart_cloture_max=float(ecart.max()),
        date_ecart_cloture_max=str(ecart.idxmax().date()),
        dividendes_differents=pd.DataFrame({"source_a": da[diff], "source_b": db[diff]}),
        seuil_points=seuil_points,
    )


def rapport_markdown(sym: str, nom_a: str, nom_b: str, r: ResultatControle) -> str:
    lignes = [
        f"# Contrôle croisé {sym} : {nom_a} contre {nom_b}",
        "",
        f"**Verdict : {'CONFORME' if r.conforme else 'NON CONFORME'}** (écart annuel < {r.seuil_points} point chaque année)",
        "",
        f"- Années comparées : {len(r.annuel)}",
        f"- Séances seulement chez {nom_a} : {len(r.seances_seulement_a)} {r.seances_seulement_a[:10]}",
        f"- Séances seulement chez {nom_b} : {len(r.seances_seulement_b)} {r.seances_seulement_b[:10]}",
        (f"- Écart relatif des clôtures : médian {r.ecart_cloture_median:.2e}, "
         f"max {r.ecart_cloture_max:.2e} le {r.date_ecart_cloture_max}"),
        f"- Dividendes différents (date ou montant) : {len(r.dividendes_differents)}",
        "",
        "| Année | " + nom_a + " | " + nom_b + " | Écart (pts) | Conforme |",
        "|---|---|---|---|---|",
    ]
    for an, row in r.annuel.iterrows():
        lignes.append(f"| {an} | {row['rendement_a'] * 100:.2f} % | {row['rendement_b'] * 100:.2f} % | "
                      f"{row['ecart_points']:+.3f} | {'oui' if row['conforme'] else '**NON**'} |")
    if len(r.dividendes_differents):
        lignes += ["", "Dividendes différents :", "", "| Date | " + nom_a + " | " + nom_b + " |", "|---|---|---|"]
        for t, row in r.dividendes_differents.iterrows():
            lignes.append(f"| {t.date()} | {row['source_a']:.4f} | {row['source_b']:.4f} |")
    return "\n".join(lignes) + "\n"
