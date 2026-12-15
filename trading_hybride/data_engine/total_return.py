"""Rendement total des ETF à partir des prix bruts et des dividendes NETS de retenue (décision P8).

Rendement de la séance t : (C_t + D_t·(1 − retenue)) / C_{t−1} − 1, où D_t est le dividende dont t est la
date ex. Les prix Yahoo `close` étant ajustés des splits, les dividendes le sont aussi : la formule est valide
à travers un split. L'indice de rendement total vaut 100 à la première séance.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def rendements_totaux(close: pd.Series, dividend: pd.Series, retenue: float) -> pd.Series:
    if not 0 <= retenue < 1:
        raise ValueError("retenue dans [0, 1)")
    r = (close + dividend.fillna(0.0) * (1 - retenue)) / close.shift(1) - 1
    return r.rename("rt")


def indice_rendement_total(close: pd.Series, dividend: pd.Series, retenue: float) -> pd.Series:
    r = rendements_totaux(close, dividend, retenue).fillna(0.0)
    return (100 * np.cumprod(1 + r)).rename("indice_rt")


def rendements_annuels(indice: pd.Series) -> pd.Series:
    """Rendement par année civile, d'une fin d'année à la suivante (première année : depuis le premier point)."""
    fins = indice.groupby(indice.index.year).last()
    debuts = fins.shift(1)
    debuts.iloc[0] = indice.iloc[0]
    return (fins / debuts - 1).rename("rendement_annuel")
