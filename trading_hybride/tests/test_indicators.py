"""Indicateurs : valeurs calculées à la main + propriété anti-données futures (section 9)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from hypothesis import given, settings
from hypothesis import strategies as st

from data_engine import indicators as ind


def _serie(vals: list[float]) -> pd.Series:
    return pd.Series(vals, index=pd.date_range("2020-01-01", periods=len(vals), freq="4h", tz="UTC"))


def test_ema_a_la_main() -> None:
    s = _serie([1, 2, 3, 4, 5])
    e = ind.ema(s, 3)
    assert np.isnan(e.iloc[0]) and np.isnan(e.iloc[1])
    assert e.iloc[2] == 2.0                      # amorce = moyenne(1,2,3)
    assert e.iloc[3] == 0.5 * 4 + 0.5 * 2.0      # alpha = 2/(3+1) = 0.5 -> 3.0
    assert e.iloc[4] == 0.5 * 5 + 0.5 * 3.0      # 4.0


def test_atr_wilder_a_la_main() -> None:
    h = _serie([10, 12, 11, 15])
    lo = _serie([8, 9, 9, 10])
    c = _serie([9, 11, 10, 14])
    # TR : [2 (H-L), max(3, 3, 0)=3, max(2, 0, 2)=2, max(5, 5, 0)=5]
    a = ind.atr(h, lo, c, 2)
    assert np.isnan(a.iloc[0])
    assert a.iloc[1] == 2.5
    assert a.iloc[2] == (2.5 * 1 + 2) / 2
    assert a.iloc[3] == (2.25 * 1 + 5) / 2


def test_plus_haut_exclut_la_bougie_courante() -> None:
    h = _serie([1, 5, 2, 3, 10])
    ph = ind.plus_haut_precedent(h, 2)
    assert np.isnan(ph.iloc[1])
    assert ph.iloc[2] == 5 and ph.iloc[3] == 5 and ph.iloc[4] == 3   # le 10 de t=4 n'est pas inclus


def test_volatilite_et_correlation() -> None:
    a = _serie([100, 101, 99, 102, 103, 101])
    lr = np.log(a / a.shift(1))
    v = ind.volatilite_realisee(a, 3)
    assert np.isclose(v.iloc[3], lr.iloc[1:4].std(ddof=1))
    assert np.isclose(ind.volatilite_realisee(a, 3, 365).iloc[3], v.iloc[3] * np.sqrt(365))
    assert np.isclose(ind.correlation_glissante(a, a * 2, 3).iloc[4], 1.0)


prix = st.lists(st.floats(min_value=1.0, max_value=1e5, allow_nan=False), min_size=30, max_size=120)


@settings(max_examples=60, deadline=None)
@given(prix, st.data())
def test_anti_donnees_futures(vals: list[float], data: st.DataObject) -> None:
    """Modifier toutes les bougies après T ne change aucune valeur d'indicateur jusqu'à T."""
    n = len(vals)
    t = data.draw(st.integers(min_value=0, max_value=n - 2))
    futur = data.draw(st.lists(st.floats(min_value=1.0, max_value=1e5), min_size=n - t - 1, max_size=n - t - 1))
    c1 = _serie(vals)
    c2 = _serie(vals[: t + 1] + futur)

    def tous(c: pd.Series) -> pd.DataFrame:
        h, lo = c * 1.01, c * 0.99
        return pd.concat([ind.ema(c, 10), ind.atr(h, lo, c, 7), ind.plus_haut_precedent(h, 5),
                          ind.volatilite_realisee(c, 5), ind.correlation_glissante(c, np.sqrt(c) + c.shift(1).fillna(1.0), 5)],
                         axis=1)

    a, b = tous(c1).iloc[: t + 1], tous(c2).iloc[: t + 1]
    pd.testing.assert_frame_equal(a, b)
