"""Schémas Pydantic de la configuration et contrôles de cohérence (section 7.4).

Toute valeur numérique utilisée par l'exécution vient d'ici, jamais d'un LLM (R1).
Les modèles sont `frozen` et refusent les clés inconnues : une faute de frappe dans un
YAML fait échouer le démarrage au lieu d'être ignorée silencieusement.
"""

from __future__ import annotations

import datetime as dt
from itertools import pairwise
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Fraction = float  # documentaire : 0.005 = 0,5 %


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ConfigIncoherente(ValueError):
    """Levée quand la configuration viole une règle de cohérence : le programme ne démarre pas."""


# --------------------------------------------------------------------------- risque (7)
class Limites(_Strict):
    risque_par_trade: Fraction = Field(gt=0, le=0.02)
    risque_ouvert_total: Fraction = Field(gt=0, le=0.05)
    position_max_par_actif: Fraction = Field(gt=0, le=1.0)
    exposition_totale_max: Fraction = Field(gt=0, le=1.0)
    levier_max: float = Field(gt=0)
    distance_min_stop_atr: float = Field(gt=0)
    distance_min_stop_pct: Fraction = Field(gt=0, lt=0.5)
    cout_max_par_trade_r: float = Field(gt=0, lt=1.0)
    correlation_seuil: float = Field(gt=0, lt=1.0)
    correlation_fenetre_jours: int = Field(ge=20)
    correlation_facteur: float = Field(gt=0, le=1.0)
    risque_ouvert_base: Literal["entree"]


class Niveau1(_Strict):
    perte_24h: Fraction = Field(gt=0, lt=1)
    pause_heures: int = Field(ge=1)


class Niveau2a(_Strict):
    drawdown: Fraction = Field(gt=0, lt=1)
    facteur_risque: float = Field(gt=0, lt=1)


class Niveau2b(_Strict):
    drawdown: Fraction = Field(gt=0, lt=1)


class Niveau3(_Strict):
    premier_controle_trades: int = Field(ge=1)
    intervalle_trades: int = Field(ge=1)
    k_ecart_type: float = Field(gt=0)


class Niveau4(_Strict):
    perte_cumulee_capital_verse: Fraction = Field(gt=0, lt=1)


class CoupeCircuits(_Strict):
    niveau_1: Niveau1
    niveau_2a: Niveau2a
    niveau_2b: Niveau2b
    niveau_3: Niveau3
    niveau_4: Niveau4


class Redemarrage(_Strict):
    signaux_paper_min: int = Field(ge=30)
    facteur_risque_reprise: float = Field(gt=0, le=0.5)


class RiskConfig(_Strict):
    mode: Literal["PAPER", "LIVE"]
    limites: Limites
    coupe_circuits: CoupeCircuits
    redemarrage: Redemarrage

    @model_validator(mode="after")
    def _coherence(self) -> RiskConfig:
        erreurs = verifier_coherence_risque(self)
        if erreurs:
            raise ConfigIncoherente("; ".join(erreurs))
        return self


def verifier_coherence_risque(cfg: RiskConfig) -> list[str]:
    """Contrôles de la section 7.4 (+ quelques garde-fous évidents). Retourne la liste des violations."""
    lim, cc = cfg.limites, cfg.coupe_circuits
    e: list[str] = []
    # 7.4 - marge pour les gaps : le risque ouvert doublé doit tenir dans la perte journalière
    if lim.risque_ouvert_total * 2 > cc.niveau_1.perte_24h:
        e.append("risque_ouvert_total x 2 dépasse la limite de perte journalière (niveau 1)")
    # 7.4
    if lim.risque_par_trade > lim.risque_ouvert_total:
        e.append("risque_par_trade dépasse risque_ouvert_total")
    # 7.4
    if lim.levier_max > 1.0:
        e.append("levier_max dépasse 1.0")
    # 7.4 - chaque seuil de drawdown doit être strictement plus large que le précédent
    seuils = [
        ("niveau_2a", cc.niveau_2a.drawdown),
        ("niveau_2b", cc.niveau_2b.drawdown),
        ("niveau_4", cc.niveau_4.perte_cumulee_capital_verse),
    ]
    for (n_prec, v_prec), (n, v) in pairwise(seuils):
        if v <= v_prec:
            e.append(f"seuil {n} ({v}) n'est pas plus large que {n_prec} ({v_prec})")
    # garde-fous complémentaires (achat seul, pas de levier)
    if lim.position_max_par_actif > lim.exposition_totale_max:
        e.append("position_max_par_actif dépasse exposition_totale_max")
    if lim.exposition_totale_max > lim.levier_max:
        e.append("exposition_totale_max dépasse levier_max")
    return e


# --------------------------------------------------------------------------- coûts (4.2)
class BrokerCouts(_Strict):
    defaut_aller_retour: Fraction = Field(gt=0, lt=0.05)
    pas_quantite: float = Field(gt=0)
    notionnel_min_usd: float = Field(ge=0)
    retenue_dividendes: Fraction | None = Field(default=None, ge=0, lt=1)
    surcharges: dict[str, float] = Field(default_factory=dict)


class CostsConfig(_Strict):
    multiplicateur_test_stress: float = Field(ge=2.0)
    par_broker: dict[str, BrokerCouts]


# --------------------------------------------------------------------------- stratégie (1.3)
class ProfilStrategie(_Strict):
    timeframe: Literal["4h", "1d"]
    ema_longue: int = Field(gt=0)
    atr_periode: int = Field(gt=0)
    n_plus_haut: list[int]
    k_atr: list[float]

    @model_validator(mode="after")
    def _grille_figee(self) -> ProfilStrategie:
        if len(set(self.n_plus_haut)) != 3 or len(set(self.k_atr)) != 3:
            raise ConfigIncoherente("la grille doit compter exactement 3 x 3 = 9 combinaisons (1.3)")
        return self


class StrategyConfig(_Strict):
    hypothese_id: str
    version: int = Field(ge=1)
    profils: dict[str, ProfilStrategie]


# --------------------------------------------------------------------------- actifs (1.2)
class Actif(_Strict):
    symbole: str
    classe: Literal["crypto", "etf"]
    profil: str
    source: str
    broker: str | None = None
    date_cotation: dt.date | None = None


class Panier(_Strict):
    gele_le: dt.date | None
    regle_selection_crypto: str
    date_reference_crypto: dt.date
    crypto: list[Actif]
    etf: list[Actif]


class SerieReference(_Strict):
    serie: str
    source: str | None


class AssetsConfig(_Strict):
    trades: list[Actif]
    panier_observation: Panier
    references: dict[str, SerieReference]

    @model_validator(mode="after")
    def _perimetre_v1(self) -> AssetsConfig:
        attendus = {("BTC/USDT", "crypto_4h"), ("SPY", "etf_1d")}
        trouves = {(a.symbole, a.profil) for a in self.trades}
        if trouves != attendus:
            raise ConfigIncoherente(f"périmètre V1 : actifs tradés attendus {attendus}, trouvés {trouves}")
        tous = [a.symbole for a in self.trades + self.panier_observation.crypto + self.panier_observation.etf]
        if len(tous) != len(set(tous)):
            raise ConfigIncoherente("un actif apparaît deux fois (tradé et observé, ou doublon)")
        return self


# --------------------------------------------------------------------------- modèles LLM (5.5)
class DatesModele(_Strict):
    fin_donnees_entrainement: dt.date | None
    date_sortie_publique: dt.date | None
    source: str | None
    verifie_le: dt.date | None

    @model_validator(mode="after")
    def _date_sourcee(self) -> DatesModele:
        a_une_date = self.fin_donnees_entrainement is not None or self.date_sortie_publique is not None
        if a_une_date and (not self.source or self.verifie_le is None):
            raise ConfigIncoherente("une date de modèle renseignée doit citer source et verifie_le (5.5)")
        return self


class RoleModele(_Strict):
    modele: str
    alternatives: list[str] = Field(default_factory=list)
    max_tokens: int | None = Field(default=None, gt=0)


class ModelsConfig(_Strict):
    critique: RoleModele
    post_mortem: RoleModele
    modeles: dict[str, DatesModele]

    @model_validator(mode="after")
    def _modeles_declares(self) -> ModelsConfig:
        utilises = {self.critique.modele, self.post_mortem.modele, *self.critique.alternatives}
        manquants = utilises - set(self.modeles)
        if manquants:
            raise ConfigIncoherente(f"modèles sans fiche de dates dans models.yaml : {sorted(manquants)}")
        return self


# --------------------------------------------------------------------------- budget
class ApiLlm(_Strict):
    plafond_mensuel_usd: float = Field(ge=0)
    delai_max_secondes: int = Field(gt=0, le=60)
    reprises: int = Field(ge=0, le=2)
    reprises_espacement_secondes: list[float]


class Capital(_Strict):
    capital_prevu_chf: float | None = Field(default=None, gt=0)
    cout_annuel_max_fraction: Fraction = Field(gt=0, le=0.02)


class BudgetConfig(_Strict):
    api_llm: ApiLlm
    capital: Capital


# --------------------------------------------------------------------------- backtest (4.3)
class FenetreWF(_Strict):
    apprentissage_mois: int = Field(gt=0)
    test_mois: int = Field(gt=0)
    pas_mois: int = Field(gt=0)
    premier_test_min: dt.date | None = None


class WalkForward(_Strict):
    crypto: FenetreWF
    etf: FenetreWF
    frontiere: Literal["cloture_forcee", "purge"]
    critere_selection_apprentissage: Literal["esperance_nette_r"]


class Bootstrap(_Strict):
    tirages: int = Field(ge=1000)
    longueur_bloc_jours: int = Field(ge=1)
    graine: int


class BacktestConfig(_Strict):
    walk_forward: WalkForward
    sous_cle: dict[str, int]
    bootstrap: Bootstrap
    plafond_hypotheses_projet: int = Field(ge=1, le=3)


# --------------------------------------------------------------------------- portes
class GatesConfig(_Strict):
    porte_2: dict[str, float]
    porte_3: dict[str, float]
    porte_4: dict[str, float]
    porte_5: dict[str, float]
    scorecard: dict[str, float]
    phase_6: dict[str, float]


# --------------------------------------------------------------------------- racine
class AppConfig(_Strict):
    risk: RiskConfig
    costs: CostsConfig
    strategy: StrategyConfig
    assets: AssetsConfig
    models: ModelsConfig
    budget: BudgetConfig
    backtest: BacktestConfig
    gates: GatesConfig
    data: DataConfig

    @model_validator(mode="after")
    def _references_croisees(self) -> AppConfig:
        e: list[str] = []
        pan = self.assets.panier_observation
        for a in self.assets.trades + pan.crypto + pan.etf:
            if a.profil not in self.strategy.profils:
                e.append(f"{a.symbole} : profil inconnu {a.profil}")
        for a in self.assets.trades:
            if a.broker is None or a.broker not in self.costs.par_broker:
                e.append(f"{a.symbole} : broker sans coûts configurés ({a.broker})")
        if self.data.total_return.retenue_dividendes != self.costs.par_broker["etf_us"].retenue_dividendes:
            e.append("retenue sur dividendes différente entre data.yaml et costs.yaml")
        if self.costs.multiplicateur_test_stress != self.gates.porte_2["multiplicateur_couts_stress"]:
            e.append("multiplicateur de stress différent entre costs.yaml et gates.yaml")
        if e:
            raise ConfigIncoherente("; ".join(e))
        return self


# --------------------------------------------------------------------------- données (3)
class SourceBinance(_Strict):
    base_url: str
    listing_url: str


class SourceYahoo(_Strict):
    chart_url: str
    user_agent: str


class SerieRef(_Strict):
    source: Literal["yahoo"]
    symbole: str


class Sources(_Strict):
    binance_archive: SourceBinance
    yahoo: SourceYahoo
    series_reference: dict[str, SerieRef]


class Disponibilite(_Strict):
    crypto_4h_minutes: int = Field(ge=0)
    etf_1d_minutes: int = Field(ge=0)


class Controles(_Strict):
    ecart_aberrant_log: dict[str, float]
    gap_ouverture_log: dict[str, float]
    meche_aberrante_log: dict[str, float]
    serie_reference_ecart_log: float = Field(gt=0)


class UniversCrypto(_Strict):
    date_reference: dt.date
    fenetre_jours: int = Field(ge=1)
    taille: int = Field(ge=1)
    quote: str
    exclus_symboles_base: list[str]
    stablecoins: list[str]
    suffixes_levier: list[str]


class TotalReturn(_Strict):
    retenue_dividendes: Fraction = Field(ge=0, lt=1)


class ControleCroise(_Strict):
    ecart_annuel_max_points: float = Field(gt=0)


class DataConfig(_Strict):
    sources: Sources
    disponibilite: Disponibilite
    controles: Controles
    univers_crypto: UniversCrypto
    total_return: TotalReturn
    controle_croise_spy: ControleCroise


AppConfig.model_rebuild()
