"""Indicateurs de la V1 (section 3.3) : EMA, ATR, plus haut glissant, volatilité réalisée, corrélation glissante.

Toutes les fonctions sont CAUSALES : la valeur en t n'utilise que les bougies ≤ t (vérifié par
tests/test_indicators.py, propriété anti-données futures). Les valeurs indisponibles pendant
l'échauffement valent NaN : aucune décision n'est possible tant qu'elles sont NaN.
Aucun autre indicateur n'est autorisé en V1 ; chaque ajout compte comme un essai (4.3).
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def ema(x: pd.Series, n: int) -> pd.Series:
    """EMA classique, alpha = 2/(n+1), amorcée par la moyenne simple des n premières valeurs.

    NaN pour les n-1 premières bougies (échauffement de `n` bougies, cf. hypothèse 01 §2).
    """
    if n < 1:
        raise ValueError("n >= 1")
    v = x.to_numpy(dtype="float64")
    out = np.full(len(v), np.nan)
    if len(v) >= n:
        a = 2.0 / (n + 1)
        out[n - 1] = v[:n].mean()
        for i in range(n, len(v)):
            out[i] = a * v[i] + (1 - a) * out[i - 1]
    return pd.Series(out, index=x.index, name=f"ema_{n}")


def true_range(high: pd.Series, low: pd.Series, close: pd.Series) -> pd.Series:
    prev = close.shift(1)
    tr = pd.concat([high - low, (high - prev).abs(), (low - prev).abs()], axis=1).max(axis=1)
    tr.iloc[0] = high.iloc[0] - low.iloc[0]
    return tr.rename("tr")


def atr(high: pd.Series, low: pd.Series, close: pd.Series, n: int) -> pd.Series:
    """ATR de Wilder : première valeur = moyenne des n premiers TR, puis (ATR·(n−1) + TR)/n."""
    tr = true_range(high, low, close).to_numpy(dtype="float64")
    out = np.full(len(tr), np.nan)
    if len(tr) >= n:
        out[n - 1] = tr[:n].mean()
        for i in range(n, len(tr)):
            out[i] = (out[i - 1] * (n - 1) + tr[i]) / n
    return pd.Series(out, index=high.index, name=f"atr_{n}")


def plus_haut_precedent(high: pd.Series, n: int) -> pd.Series:
    """Plus haut des n bougies PRÉCÉDENTES (la bougie t est exclue) : max(H[t-n] … H[t-1])."""
    return high.shift(1).rolling(n, min_periods=n).max().rename(f"ph_{n}")


def log_rendements(close: pd.Series) -> pd.Series:
    return np.log(close / close.shift(1)).rename("logret")


def volatilite_realisee(close: pd.Series, n: int, periodes_par_an: float | None = None) -> pd.Series:
    """Écart-type des n derniers log-rendements (ddof=1), annualisé si `periodes_par_an` est donné."""
    v = log_rendements(close).rolling(n, min_periods=n).std(ddof=1)
    if periodes_par_an is not None:
        v = v * np.sqrt(periodes_par_an)
    return v.rename(f"vol_{n}")


def correlation_glissante(a: pd.Series, b: pd.Series, n: int) -> pd.Series:
    """Corrélation de Pearson glissante des log-rendements de deux séries alignées sur le même index."""
    ra, rb = log_rendements(a), log_rendements(b)
    return ra.rolling(n, min_periods=n).corr(rb).rename(f"corr_{n}")
