"""Pipeline de données de la phase 1.

    python -m data_engine.pipeline univers        # applique la règle du panier crypto (P11)
    python -m data_engine.pipeline telecharger    # bruts : Binance (archives) + Yahoo (instantané du jour)
    python -m data_engine.pipeline construire     # contrôles + données transformées + empreintes
    python -m data_engine.pipeline reproductibilite  # compare les deux derniers instantanés Yahoo
    python -m data_engine.pipeline controle-croise   # SPY : Yahoo contre Tiingo (clé requise)
    python -m data_engine.pipeline verifier       # recalcule toutes les empreintes des bruts

Les données transformées sont reconstruites de façon déterministe depuis les bruts : même bruts = mêmes
empreintes de contenu.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

import pandas as pd

from config.loader import charger
from config.schema import AppConfig
from data_engine import calendars, quality
from data_engine.sources.binance_archive import SOURCE as SRC_BINANCE
from data_engine.sources.binance_archive import BinanceArchive, parser_zip
from data_engine.sources.http import Introuvable
from data_engine.sources.yahoo import SOURCE as SRC_YAHOO
from data_engine.sources.yahoo import Yahoo, parse_chart
from data_engine.store import DATA_DIR, RawStore, empreinte_dataframe
from data_engine.total_return import indice_rendement_total
from data_engine.universe import RegleUnivers, classer

PROCESSED = DATA_DIR / "processed"
MANIFESTE_PROCESSED = DATA_DIR / "manifest" / "processed.json"
RESOLUTIONS = DATA_DIR / "anomalies_resolues.yaml"
RAPPORT_QUALITE = DATA_DIR / "manifest" / "qualite.json"
DOCS = Path(__file__).resolve().parents[1] / "docs"


def _clients(cfg: AppConfig, store: RawStore) -> tuple[BinanceArchive, Yahoo]:
    s = cfg.data.sources
    return (BinanceArchive(store, s.binance_archive.base_url, s.binance_archive.listing_url),
            Yahoo(store, s.yahoo.chart_url, s.yahoo.user_agent))


def _regle(cfg: AppConfig) -> RegleUnivers:
    u = cfg.data.univers_crypto
    return RegleUnivers(u.date_reference, u.fenetre_jours, u.taille, u.quote, tuple(u.exclus_symboles_base),
                        tuple(u.stablecoins), tuple(u.suffixes_levier))


def _paire_binance(symbole: str) -> str:
    return symbole.replace("/", "")


# ------------------------------------------------------------------ univers
def cmd_univers(cfg: AppConfig, store: RawStore) -> pd.DataFrame:
    binance, _ = _clients(cfg, store)
    regle = _regle(cfg)
    debut, fin = regle.fenetre()
    mois = sorted({p.strftime("%Y-%m") for p in pd.date_range(debut, fin - pd.Timedelta(days=1), freq="D")})
    volumes: dict[str, pd.Series] = {}
    candidats = [s for s in binance.symboles() if regle.base(s) is not None]
    print(f"{len(candidats)} paires {regle.quote} dans les archives ; recherche de celles cotées en {mois}")
    for sym in candidats:
        morceaux = []
        for m in mois:
            try:
                morceaux.append(parser_zip(binance.mensuel(sym, "1d", m)))
            except Introuvable:
                continue
        if morceaux:
            volumes[sym] = pd.concat(morceaux)["quote_volume"]
    tab = classer(volumes, regle)
    (DOCS / "univers").mkdir(parents=True, exist_ok=True)
    tab.to_csv(DOCS / "univers" / "panier_crypto_classement.csv", index=False)
    print(tab.head(25).to_string())
    return tab


# ------------------------------------------------------------------ téléchargement
def _symboles_etf(cfg: AppConfig) -> list[str]:
    return ([a.symbole for a in cfg.assets.trades if a.classe == "etf"]
            + [a.symbole for a in cfg.assets.panier_observation.etf])


def _symboles_crypto(cfg: AppConfig) -> list[str]:
    return ([a.symbole for a in cfg.assets.trades if a.classe == "crypto"]
            + [a.symbole for a in cfg.assets.panier_observation.crypto])


def _series_reference(cfg: AppConfig) -> list[str]:
    return [s.symbole for s in cfg.data.sources.series_reference.values()]


def cmd_telecharger(cfg: AppConfig, store: RawStore, aujourd_hui: dt.date) -> None:
    binance, yahoo = _clients(cfg, store)
    for sym in _symboles_crypto(cfg):
        df = binance.historique(_paire_binance(sym), "4h", aujourd_hui)
        print(f"{sym:10s} 4h : {len(df):6d} bougies {df.index.min()} → {df.index.max()}")
    maintenant = dt.datetime.now(dt.UTC)
    for sym in _symboles_etf(cfg) + _series_reference(cfg):
        rel, contenu = yahoo.instantane(sym, maintenant)
        df, _ = parse_chart(contenu)
        print(f"{sym:10s} 1d : {len(df):6d} séances {df.index.min().date()} → {df.index.max().date()} ({rel})")


# ------------------------------------------------------------------ construction
def _instant_instantane(nom_fichier: str) -> pd.Timestamp:
    return pd.Timestamp(dt.datetime.strptime(Path(nom_fichier).stem, "%Y%m%dT%H%M%SZ").replace(tzinfo=dt.UTC))


def _construire_crypto(cfg: AppConfig, store: RawStore, sym: str, instant: pd.Timestamp,
                       resolutions: list[quality.Resolution]) -> tuple[pd.DataFrame, list[quality.Anomalie]]:
    paire = _paire_binance(sym)
    fichiers = sorted(store.chemin(SRC_BINANCE, f"monthly/klines/{paire}/4h").glob("*.zip")) + sorted(
        store.chemin(SRC_BINANCE, f"daily/klines/{paire}/4h").glob("*.zip"))
    if not fichiers:
        raise FileNotFoundError(f"aucune archive pour {sym}")
    brut = pd.concat([parser_zip(f.read_bytes()) for f in fichiers])
    brut = calendars.horodater_crypto(brut, calendars.DUREE_4H, cfg.data.disponibilite.crypto_4h_minutes)
    c = cfg.data.controles
    fin_attendue = min(brut.index.max(), instant - calendars.DUREE_4H)
    attendu = calendars.grille_crypto(brut.index.min(), fin_attendue)
    anomalies = quality.controler(sym, brut, attendu, seuil_ecart=c.ecart_aberrant_log["crypto_4h"],
                                  seuil_gap=c.gap_ouverture_log["crypto_4h"],
                                  seuil_meche=c.meche_aberrante_log["crypto_4h"], instant_reference=instant,
                                  pas=calendars.DUREE_4H)
    return _nettoyer(brut, anomalies, resolutions, instant), anomalies


def _construire_etf(cfg: AppConfig, store: RawStore, sym: str, resolutions: list[quality.Resolution],
                    reference: bool = False) -> tuple[pd.DataFrame, list[quality.Anomalie], pd.Timestamp]:
    dossier = store.chemin(SRC_YAHOO, sym.replace("^", "IDX_").replace("=", "_"))
    dernier = max(dossier.glob("*.json"))
    instant = _instant_instantane(dernier.name)
    df, _meta = parse_chart(dernier.read_bytes())
    df = calendars.horodater_etf(df, cfg.data.disponibilite.etf_1d_minutes)
    c = cfg.data.controles
    if reference:
        # Séries de référence (taux, change) : pas de calendrier NYSE strict, pas d'OHLC exploitable.
        seuil = c.serie_reference_ecart_log if sym == "CHF=X" else 10.0
        anomalies = quality.controler(sym, df, df.index, seuil_ecart=seuil, seuil_gap=10.0,
                                      instant_reference=instant, pas=None)
        anomalies = [a for a in anomalies if a.type in ("DOUBLON", "ECART_ABERRANT", "NON_TRIE")]
        anomalies += [quality.Anomalie(sym, "PRIX_NUL", quality._ts(t), quality._ts(t), "valeur manquante")
                      for t in df.index[df["close"].isna()]]
        propre = df[~df.index.duplicated(keep="first")]
        propre = propre[propre["close"].notna()]
        return propre, anomalies, instant
    seances = calendars.seances_nyse(df.index.min(), df.index.max())
    anomalies = quality.controler(sym, df, seances, seuil_ecart=c.ecart_aberrant_log["etf_1d"],
                                  seuil_gap=c.gap_ouverture_log["etf_1d"], seuil_meche=c.meche_aberrante_log["etf_1d"],
                                  instant_reference=instant, pas=None)
    propre = _nettoyer(df, anomalies, resolutions, instant)
    propre["indice_rt"] = indice_rendement_total(propre["close"], propre["dividend"],
                                                 cfg.data.total_return.retenue_dividendes)
    return propre, anomalies, instant


def _nettoyer(df: pd.DataFrame, anomalies: list[quality.Anomalie], resolutions: list[quality.Resolution],
              instant: pd.Timestamp) -> pd.DataFrame:
    """Retire seulement : doublons exacts (premier gardé), bougies incomplètes, bougies EXCLUES par résolution."""
    out = df[~df.index.duplicated(keep="first")].sort_index()
    out = out[out["cloture_a"].notna() & (out["cloture_a"] <= instant)]
    for a in quality.exclusions(anomalies, resolutions):
        cle = out.index.tz_localize("UTC") if out.index.tz is None else out.index
        out = out[~((cle >= a.debut) & (cle <= a.fin))]
    return out


def cmd_construire(cfg: AppConfig, store: RawStore) -> dict[str, Any]:
    resolutions = quality.charger_resolutions(RESOLUTIONS)
    instant_crypto = pd.Timestamp(dt.datetime.now(dt.UTC))
    manifeste: dict[str, Any] = {}
    toutes: list[quality.Anomalie] = []
    for sym in _symboles_crypto(cfg):
        df, an = _construire_crypto(cfg, store, sym, instant_crypto, resolutions)
        manifeste[sym] = _ecrire(df, "crypto_4h", sym)
        toutes += an
    for sym in _symboles_etf(cfg):
        df, an, _ = _construire_etf(cfg, store, sym, resolutions)
        manifeste[sym] = _ecrire(df, "etf_1d", sym)
        toutes += an
    for sym in _series_reference(cfg):
        df, an, _ = _construire_etf(cfg, store, sym, resolutions, reference=True)
        manifeste[sym] = _ecrire(df[["close"]], "reference_1d", sym)
        toutes += an
    restantes = quality.non_resolues(toutes, resolutions)
    bloques = sorted({a.actif for a in restantes})
    for sym, m in manifeste.items():
        m["entrees_bloquees"] = sym in bloques
    MANIFESTE_PROCESSED.parent.mkdir(parents=True, exist_ok=True)
    MANIFESTE_PROCESSED.write_text(json.dumps(manifeste, indent=2, ensure_ascii=False, sort_keys=True) + "\n")
    RAPPORT_QUALITE.write_text(json.dumps(
        {"anomalies": [_ser(a) | {"resolue": a not in restantes} for a in toutes],
         "non_resolues": len(restantes), "actifs_bloques": bloques},
        indent=1, ensure_ascii=False) + "\n")
    print(f"{len(toutes)} anomalies détectées, {len(restantes)} non résolues ; actifs bloqués : {bloques}")
    return manifeste


def _ser(a: quality.Anomalie) -> dict[str, str]:
    d = asdict(a)
    return {k: (v.isoformat() if isinstance(v, pd.Timestamp) else v) for k, v in d.items()}


def _ecrire(df: pd.DataFrame, profil: str, sym: str) -> dict[str, Any]:
    cible = PROCESSED / profil / f"{sym.replace('/', '_').replace('^', 'IDX_').replace('=', '_')}.parquet"
    cible.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(cible)
    return {"fichier": str(cible.relative_to(DATA_DIR)), "lignes": len(df),
            "premiere": str(df.index.min()), "derniere": str(df.index.max()),
            "empreinte_contenu": empreinte_dataframe(df)}


# ------------------------------------------------------------------ reproductibilité
def cmd_reproductibilite(cfg: AppConfig, store: RawStore) -> dict[str, Any]:
    """Compare, pour chaque série Yahoo, les deux derniers instantanés sur les bougies clôturées communes."""
    _, yahoo = _clients(cfg, store)
    res: dict[str, Any] = {}
    for sym in _symboles_etf(cfg) + _series_reference(cfg):
        inst = yahoo.instantanes(sym)
        if len(inst) < 2:
            res[sym] = "un seul instantané"
            continue
        a, _ = parse_chart(inst[-2])
        b, _ = parse_chart(inst[-1])
        commun = a.index.intersection(b.index)[:-1]  # la dernière séance commune peut être incomplète dans a
        cols = ["open", "high", "low", "close", "volume", "dividend"]
        ea, eb = empreinte_dataframe(a.loc[commun, cols]), empreinte_dataframe(b.loc[commun, cols])
        if ea == eb:
            res[sym] = {"identique": True, "seances": len(commun)}
        else:
            diff = (a.loc[commun, cols] - b.loc[commun, cols]).abs()
            lignes = diff[(diff > 1e-6).any(axis=1)]
            res[sym] = {"identique": False, "seances": len(commun), "lignes_differentes": len(lignes),
                        "exemples": [str(t.date()) for t in lignes.index[:5]]}
    # Binance : second téléchargement de chaque archive des actifs utilisés, comparé au manifeste.
    from data_engine.sources.http import telecharger
    from data_engine.store import sha256_octets

    paires = {_paire_binance(s) for s in _symboles_crypto(cfg)}
    ecarts, n = [], 0
    for e in store.manifeste(SRC_BINANCE):
        if "/4h/" not in e.chemin or e.chemin.split("/")[3] not in paires:
            continue
        n += 1
        if sha256_octets(telecharger(e.url)) != e.sha256:
            ecarts.append(e.chemin)
    res["binance_archive"] = {"fichiers_retelecharges": n, "differents": ecarts}
    print(json.dumps(res, indent=1))
    (DATA_DIR / "manifest" / "reproductibilite.json").write_text(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
    return res


def cmd_controle_croise(cfg: AppConfig, store: RawStore, symbole: str = "SPY") -> bool:
    """Porte 1, critère 4 : Yahoo (dernier instantané) contre Tiingo (téléchargé maintenant)."""
    from data_engine.cross_check import comparer, rapport_markdown
    from data_engine.sources.tiingo import parse_tiingo, telecharger_tiingo

    _, yahoo = _clients(cfg, store)
    y, _ = parse_chart(yahoo.dernier_instantane(symbole))
    instant = pd.Timestamp(dt.datetime.now(dt.UTC))
    y = y[y.index < instant.tz_localize(None).normalize()]          # séance du jour exclue (incomplète)
    _, contenu = telecharger_tiingo(store, symbole, y.index.min().date())
    t = parse_tiingo(contenu)
    t = t[t.index < instant.tz_localize(None).normalize()]
    res = comparer(y[["close", "dividend"]], t, cfg.data.controle_croise_spy.ecart_annuel_max_points)
    cible = DOCS / "rapports_portes" / f"controle_croise_{symbole}.md"
    cible.write_text(rapport_markdown(symbole, "Yahoo", "Tiingo", res), encoding="utf-8")
    print(f"{symbole} : {'CONFORME' if res.conforme else 'NON CONFORME'} ; rapport {cible}")
    return res.conforme


def cmd_verifier(store: RawStore) -> int:
    ecarts = store.verifier(SRC_BINANCE) + store.verifier(SRC_YAHOO) + store.verifier("tiingo")
    print("bruts intacts" if not ecarts else "\n".join(ecarts))
    return 1 if ecarts else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("commande", choices=["univers", "telecharger", "construire", "reproductibilite",
                                             "controle-croise", "verifier"])
    args = p.parse_args(argv)
    cfg, h = charger()
    store = RawStore()
    print(f"configuration {h[:16]}")
    if args.commande == "univers":
        cmd_univers(cfg, store)
    elif args.commande == "telecharger":
        cmd_telecharger(cfg, store, dt.datetime.now(dt.UTC).date())
    elif args.commande == "construire":
        cmd_construire(cfg, store)
    elif args.commande == "reproductibilite":
        cmd_reproductibilite(cfg, store)
    elif args.commande == "controle-croise":
        return 0 if cmd_controle_croise(cfg, store) else 2
    else:
        return cmd_verifier(store)
    return 0


if __name__ == "__main__":
    sys.exit(main())
