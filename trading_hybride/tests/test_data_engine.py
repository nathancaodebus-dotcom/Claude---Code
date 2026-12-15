"""Phase 1 : stockage immuable, sources (analyse hors ligne), calendrier, contrôles qualité, rendement total, univers."""

from __future__ import annotations

import datetime as dt
import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from data_engine import calendars, quality
from data_engine.sources.binance_archive import ChecksumInvalide, _verifier_checksum, parser_zip
from data_engine.sources.yahoo import parse_chart
from data_engine.store import DonneeImmuableError, RawStore, empreinte_dataframe, sha256_octets
from data_engine.total_return import indice_rendement_total, rendements_annuels, rendements_totaux
from data_engine.universe import RegleUnivers, classer


# ------------------------------------------------------------------ stockage
def test_brut_immuable(tmp_path: Path) -> None:
    s = RawStore(tmp_path)
    e = s.ecrire("src", "a/b.bin", b"abc", "http://x")
    assert e.sha256 == sha256_octets(b"abc")
    s.ecrire("src", "a/b.bin", b"abc", "http://x")          # même contenu : sans effet
    assert len(s.manifeste("src")) == 1
    with pytest.raises(DonneeImmuableError):
        s.ecrire("src", "a/b.bin", b"abd", "http://x")
    assert s.verifier("src") == []


def test_modification_d_un_octet_detectee(tmp_path: Path) -> None:
    s = RawStore(tmp_path)
    s.ecrire("src", "f.bin", b"donnees", "u")
    p = s.chemin("src", "f.bin")
    p.chmod(0o644)
    p.write_bytes(b"donneeS")
    assert s.verifier("src") == ["modifié : src/f.bin"]


def test_empreinte_contenu_stable() -> None:
    df = pd.DataFrame({"a": [1.0, 2.0]}, index=pd.date_range("2020", periods=2, tz="UTC"))
    assert empreinte_dataframe(df) == empreinte_dataframe(df.iloc[::-1])   # ordre indifférent
    assert empreinte_dataframe(df) != empreinte_dataframe(df * 1.0000001)


# ------------------------------------------------------------------ Binance
def _zip(lignes: list[str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("X-4h-2025-01.csv", "\n".join(lignes))
    return buf.getvalue()


def test_binance_ms_et_microsecondes_et_entete() -> None:
    ms = "1502942400000,4261.48,4349.99,4261.32,4349.99,82.08,1502956799999,353194.3,334,64.0,275647.4,0"
    us = "1740787200000000,84349.95,85678.11,83824.78,85330.84,5097.79,1740801599999999,432255124.2,779615,2846.3,241407664.1,0"
    entete = "open_time,open,high,low,close,volume,close_time,quote_volume,count,tbv,tqv,ignore"
    df = parser_zip(_zip([entete, ms, us]))
    assert list(df.index) == [pd.Timestamp("2017-08-17 04:00", tz="UTC"), pd.Timestamp("2025-03-01 00:00", tz="UTC")]
    assert df["close"].iloc[1] == 85330.84


def test_binance_checksum() -> None:
    _verifier_checksum(b"abc", f"{sha256_octets(b'abc')}  f.zip".encode(), "f")
    with pytest.raises(ChecksumInvalide):
        _verifier_checksum(b"abd", f"{sha256_octets(b'abc')}  f.zip".encode(), "f")


# ------------------------------------------------------------------ Yahoo
def _chart(ts: list[int], close: list[float], div: dict[int, float]) -> bytes:
    return json.dumps({"chart": {"error": None, "result": [{
        "meta": {"symbol": "SPY", "exchangeTimezoneName": "America/New_York"},
        "timestamp": ts,
        "events": {"dividends": {str(k): {"amount": v, "date": k} for k, v in div.items()}},
        "indicators": {"quote": [{"open": close, "high": close, "low": close, "close": close,
                                  "volume": [1] * len(ts)}],
                       "adjclose": [{"adjclose": close}]}}]}}).encode()


def test_yahoo_dates_de_seance_et_dividendes() -> None:
    # 2020-03-19 et 2020-03-20 à 13:30 UTC (09:30 New York, heure d'été)
    t1, t2 = 1584624600, 1584711000
    df, _ = parse_chart(_chart([t1, t2], [100.0, 101.0], {t2: 1.5}))
    assert list(df.index.date) == [dt.date(2020, 3, 19), dt.date(2020, 3, 20)]
    assert df["dividend"].tolist() == [0.0, 1.5]


def test_yahoo_reponse_vide_refusee() -> None:
    with pytest.raises(ValueError):
        parse_chart(json.dumps({"chart": {"error": {"code": "Not Found"}, "result": None}}).encode())


# ------------------------------------------------------------------ calendrier
def test_calendrier_nyse_demi_seance_fermeture_et_heure_d_ete() -> None:
    idx = pd.DatetimeIndex(["2020-11-27", "2020-03-06", "2020-03-09"], name="seance")
    df = calendars.horodater_etf(pd.DataFrame({"close": [1.0, 1.0, 1.0]}, index=idx), 15)
    # demi-séance après Thanksgiving : clôture 13:00 New York = 18:00 UTC
    assert df.loc["2020-11-27", "cloture_a"] == pd.Timestamp("2020-11-27 18:00", tz="UTC")
    # avant / après le passage à l'heure d'été (8 mars 2020) : 21:00 puis 20:00 UTC
    assert df.loc["2020-03-06", "cloture_a"] == pd.Timestamp("2020-03-06 21:00", tz="UTC")
    assert df.loc["2020-03-09", "cloture_a"] == pd.Timestamp("2020-03-09 20:00", tz="UTC")
    assert df.loc["2020-03-09", "disponible_a"] == pd.Timestamp("2020-03-09 20:15", tz="UTC")
    seances = calendars.seances_nyse(pd.Timestamp("2025-01-08"), pd.Timestamp("2025-01-10"))
    assert pd.Timestamp("2025-01-09") not in seances     # fermeture exceptionnelle (deuil national)
    assert pd.Timestamp("2025-01-08") in seances


# ------------------------------------------------------------------ qualité
def _ohlc(n: int = 10) -> pd.DataFrame:
    idx = calendars.grille_crypto(pd.Timestamp("2021-01-01", tz="UTC"), pd.Timestamp("2021-01-01", tz="UTC")
                                  + (n - 1) * calendars.DUREE_4H)
    c = pd.Series(np.linspace(100, 110, n), index=idx)
    df = pd.DataFrame({"open": c, "high": c * 1.01, "low": c * 0.99, "close": c, "volume": 1.0})
    return calendars.horodater_crypto(df, calendars.DUREE_4H, 1)


def _controle(df: pd.DataFrame, attendu: pd.DatetimeIndex | None = None) -> list[quality.Anomalie]:
    return quality.controler("X", df, df.index.unique() if attendu is None else attendu, seuil_ecart=0.25,
                             seuil_gap=0.10, seuil_meche=0.40, instant_reference=pd.Timestamp("2030-01-01", tz="UTC"),
                             pas=calendars.DUREE_4H)


def test_serie_propre_sans_anomalie() -> None:
    assert _controle(_ohlc()) == []


@pytest.mark.parametrize("type_attendu", ["DOUBLON", "PRIX_NUL", "OHLC_INCOHERENT", "ECART_ABERRANT",
                                          "GAP_OUVERTURE", "MECHE_ABERRANTE", "VOLUME_NUL", "TROU",
                                          "BOUGIE_INCOMPLETE"])
def test_chaque_anomalie_injectee_est_detectee(type_attendu: str) -> None:
    df = _ohlc()
    attendu = df.index
    t = df.index[5]
    if type_attendu == "DOUBLON":
        df = pd.concat([df, df.iloc[[5]]])
    elif type_attendu == "PRIX_NUL":
        df.loc[t, "low"] = 0.0
    elif type_attendu == "OHLC_INCOHERENT":
        df.loc[t, "high"] = df.loc[t, "close"] * 0.9
    elif type_attendu == "ECART_ABERRANT":
        df.loc[t, ["open", "high", "low", "close"]] = [100.0, 200.0, 100.0, 200.0]
    elif type_attendu == "GAP_OUVERTURE":
        df.loc[t, ["open", "low"]] = [80.0, 80.0]
    elif type_attendu == "MECHE_ABERRANTE":
        df.loc[t, "low"] = 0.0001          # cas réel LINK/USDT 2020-03-12
    elif type_attendu == "VOLUME_NUL":
        df.loc[t, "volume"] = 0.0
    elif type_attendu == "TROU":
        df = df.drop(index=df.index[4:6])
    elif type_attendu == "BOUGIE_INCOMPLETE":
        an = quality.controler("X", df, attendu, seuil_ecart=0.25, seuil_gap=0.1,
                               instant_reference=df["cloture_a"].iloc[-2], pas=calendars.DUREE_4H)
        assert [a.type for a in an] == ["BOUGIE_INCOMPLETE"]
        assert quality.non_resolues(an, []) == []      # informatif : ne bloque pas
        return
    types = {a.type for a in _controle(df, attendu)}
    assert type_attendu in types
    if type_attendu == "TROU":
        trou = [a for a in _controle(df, attendu) if a.type == "TROU"]
        assert len(trou) == 1 and trou[0].detail.startswith("2 ")   # plage regroupée


def test_resolution_debloque_et_exige_justification(tmp_path: Path) -> None:
    df = _ohlc().drop(index=_ohlc().index[4:6])
    an = _controle(df, _ohlc().index)
    assert quality.non_resolues(an, [])                       # non résolue : bloque
    f = tmp_path / "r.yaml"
    f.write_text("- {actif: X, type: TROU, debut: '2021-01-01T16:00Z', fin: '2021-01-01T20:00Z', "
                 "decision: ACCEPTEE, justification: maintenance de la plateforme}\n")
    assert quality.non_resolues(an, quality.charger_resolutions(f)) == []
    f.write_text("- {actif: X, type: TROU, debut: '2021-01-01', fin: '2021-01-02', decision: ACCEPTEE, "
                 "justification: ''}\n")
    with pytest.raises(ValueError):
        quality.charger_resolutions(f)


# ------------------------------------------------------------------ rendement total
def test_rendement_total_net_de_retenue() -> None:
    idx = pd.date_range("2020-12-30", periods=3, freq="D")
    close = pd.Series([100.0, 99.0, 100.0], index=idx)
    div = pd.Series([0.0, 2.0, 0.0], index=idx)
    r = rendements_totaux(close, div, 0.15)
    assert np.isclose(r.iloc[1], (99 + 2 * 0.85) / 100 - 1)
    ind = indice_rendement_total(close, div, 0.15)
    assert ind.iloc[0] == 100
    assert np.isclose(ind.iloc[-1], 100 * (1 + r.iloc[1]) * (1 + r.iloc[2]))
    ann = rendements_annuels(ind)
    assert np.isclose((1 + ann).prod(), ind.iloc[-1] / 100)


# ------------------------------------------------------------------ univers
def test_regle_univers() -> None:
    regle = RegleUnivers(dt.date(2020, 1, 1), 30, 2, "USDT", ("BTC",), ("USDC", "TUSD"), ("UP", "DOWN", "BULL", "BEAR"))
    jours = pd.date_range("2019-12-02", periods=30, freq="D", tz="UTC")
    vol = {
        "BTCUSDT": pd.Series(1e9, index=jours), "USDCUSDT": pd.Series(5e8, index=jours),
        "ETHUSDT": pd.Series(3e8, index=jours), "BNBBULLUSDT": pd.Series(9e8, index=jours),
        "XRPUSDT": pd.Series(2e8, index=jours), "LTCUSDT": pd.Series(1e8, index=jours),
        "NEWUSDT": pd.Series(9e9, index=jours[-5:]),   # cotée trop tard
        "ETHBTC": pd.Series(9e9, index=jours),
    }
    tab = classer(vol, regle)
    assert tab.loc[tab["retenu"], "symbole"].tolist() == ["ETHUSDT", "XRPUSDT"]
    motifs = dict(zip(tab["symbole"], tab["motif_exclusion"], strict=True))
    assert motifs["BTCUSDT"] == "actif exclu (tradé)"
    assert motifs["USDCUSDT"].startswith("stablecoin")
    assert motifs["BNBBULLUSDT"] == "jeton à levier"
    assert motifs["NEWUSDT"].startswith("historique insuffisant")
    # la fenêtre exclut le jour de référence lui-même (pas de donnée du 2020-01-01)
    debut, fin = regle.fenetre()
    assert fin == pd.Timestamp("2020-01-01", tz="UTC") and debut == pd.Timestamp("2019-12-02", tz="UTC")


# ------------------------------------------------------------------ DuckDB
def test_duckdb_vues(tmp_path: Path) -> None:
    from data_engine.db import connecter

    d = tmp_path / "processed" / "crypto_4h"
    d.mkdir(parents=True)
    _ohlc(5).to_parquet(d / "BTC_USDT.parquet")
    con = connecter(tmp_path)
    n, actif = con.execute("SELECT count(*), any_value(actif) FROM crypto_4h").fetchone()
    assert (n, actif) == (5, "BTC_USDT")


# ------------------------------------------------------------------ Tiingo et contrôle croisé
def _tiingo_json(lignes: list[tuple[str, float, float, float]]) -> bytes:
    return json.dumps([{"date": f"{d}T00:00:00.000Z", "close": c, "divCash": dv, "splitFactor": sp,
                        "open": c, "high": c, "low": c, "volume": 1, "adjClose": c}
                       for d, c, dv, sp in lignes]).encode()


def test_tiingo_ajuste_les_splits_comme_yahoo() -> None:
    from data_engine.sources.tiingo import parse_tiingo

    # split 2:1 le 2020-01-03 : prix 100 -> 50 ; les valeurs antérieures sont divisées par 2
    df = parse_tiingo(_tiingo_json([("2020-01-02", 100.0, 1.0, 1.0), ("2020-01-03", 50.0, 0.0, 2.0),
                                    ("2020-01-06", 51.0, 0.0, 1.0)]))
    assert df["close"].tolist() == [50.0, 50.0, 51.0]
    assert df["dividend"].tolist() == [0.5, 0.0, 0.0]
    assert df.index[0] == pd.Timestamp("2020-01-02")


def test_tiingo_reponse_invalide_refusee() -> None:
    from data_engine.sources.tiingo import parse_tiingo

    with pytest.raises(ValueError):
        parse_tiingo(b'{"detail": "Invalid token."}')
    with pytest.raises(ValueError):
        parse_tiingo(b"[]")


def test_tiingo_cle_refusee_aucun_stockage(tmp_path: Path) -> None:
    from data_engine.sources.tiingo import CleAbsente, telecharger_tiingo

    class Rep:
        status_code = 401
        content = b'{"detail": "Please supply a token"}'

    class Session:
        def get(self, *a: object, **k: object) -> Rep:
            return Rep()

    store = RawStore(tmp_path)
    with pytest.raises(CleAbsente):
        telecharger_tiingo(store, "SPY", dt.date(2020, 1, 1), session=Session())  # type: ignore[arg-type]
    assert store.manifeste("tiingo") == []


def _deux_sources(decalage: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    idx = pd.bdate_range("2019-12-30", "2021-12-31")
    close = pd.Series(np.linspace(100, 130, len(idx)), index=idx)
    div = pd.Series(0.0, index=idx)
    div.iloc[[50, 300]] = 1.2
    a = pd.DataFrame({"close": close, "dividend": div})
    b = a.copy()
    b.loc[b.index.year == 2021, "close"] *= 1 + decalage   # écart de niveau en 2021 seulement
    return a, b


def test_controle_croise_conforme_et_non_conforme() -> None:
    from data_engine.cross_check import comparer, rapport_markdown

    a, b = _deux_sources(0.0)
    r = comparer(a, b, 0.5)
    assert r.conforme and r.ecart_cloture_max == 0 and len(r.dividendes_differents) == 0
    a, b = _deux_sources(0.01)        # +1 % en 2021 -> écart de rendement 2021 ≈ 1 point
    r = comparer(a, b, 0.5)
    assert not r.conforme
    assert not bool(r.annuel.loc[2021, "conforme"])
    assert "NON CONFORME" in rapport_markdown("SPY", "Yahoo", "Tiingo", r)


def test_controle_croise_detecte_dividende_different() -> None:
    from data_engine.cross_check import comparer

    a, b = _deux_sources(0.0)
    b.iloc[300, b.columns.get_loc("dividend")] = 1.5
    r = comparer(a, b, 0.5)
    assert len(r.dividendes_differents) == 1
