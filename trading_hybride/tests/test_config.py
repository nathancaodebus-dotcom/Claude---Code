"""Phase 0 : la configuration livrée est valide, et chaque règle de cohérence (7.4) fait refuser le démarrage."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from config.loader import CONFIG_DIR, FICHIERS, charger, empreinte, lire_brut
from config.schema import ConfigIncoherente


def _ecrire(tmp: Path, brut: dict[str, Any]) -> Path:
    for nom in FICHIERS:
        (tmp / f"{nom}.yaml").write_text(yaml.safe_dump(brut[nom], allow_unicode=True), encoding="utf-8")
    return tmp


def _charger_modifie(tmp_path: Path, mutation: Any, env: dict[str, str] | None = None) -> None:
    brut = copy.deepcopy(lire_brut())
    mutation(brut)
    charger(_ecrire(tmp_path, brut), env=env or {})


def test_configuration_livree_valide() -> None:
    cfg, h = charger(env={})
    assert cfg.risk.mode == "PAPER"  # R8 : PAPER par défaut
    assert len(h) == 64


def test_empreinte_stable_et_sensible() -> None:
    brut = lire_brut()
    assert empreinte(brut) == empreinte(copy.deepcopy(brut))
    brut["risk"]["limites"]["risque_par_trade"] = 0.004
    assert empreinte(brut) != empreinte(lire_brut())


@pytest.mark.parametrize(
    "mutation, motif",
    [
        # 7.4 : risque ouvert x 2 > perte journalière
        (lambda b: b["risk"]["limites"].__setitem__("risque_ouvert_total", 0.015), "perte journalière"),
        # 7.4 : risque par trade > risque ouvert total
        (lambda b: b["risk"]["limites"].__setitem__("risque_par_trade", 0.012), "risque_par_trade"),
        # 7.4 : levier > 1
        (lambda b: b["risk"]["limites"].__setitem__("levier_max", 1.5), "levier_max"),
        # 7.4 : drawdown 2b plus serré que 2a
        (lambda b: b["risk"]["coupe_circuits"]["niveau_2b"].__setitem__("drawdown", 0.07), "niveau_2b"),
        # 7.4 : niveau 4 plus serré que 2b
        (
            lambda b: b["risk"]["coupe_circuits"]["niveau_4"].__setitem__("perte_cumulee_capital_verse", 0.10),
            "niveau_4",
        ),
    ],
)
def test_coherence_7_4_refuse_le_demarrage(tmp_path: Path, mutation: Any, motif: str) -> None:
    with pytest.raises(ValidationError, match=motif):
        _charger_modifie(tmp_path, mutation)


def test_cle_inconnue_refusee(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        _charger_modifie(tmp_path, lambda b: b["risk"]["limites"].__setitem__("risque_par_trad", 0.01))


def test_grille_strategie_figee_a_9(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="9 combinaisons"):
        _charger_modifie(tmp_path, lambda b: b["strategy"]["profils"]["crypto_4h"]["n_plus_haut"].append(240))


def test_perimetre_v1_actifs_trades(tmp_path: Path) -> None:
    def ajoute_eth(b: dict[str, Any]) -> None:
        b["assets"]["trades"].append(
            {"symbole": "ETH/USDT", "classe": "crypto", "profil": "crypto_4h", "source": "binance",
             "broker": "binance_spot"}
        )

    with pytest.raises(ValidationError, match="périmètre V1"):
        _charger_modifie(tmp_path, ajoute_eth)


def test_date_modele_sans_source_refusee(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="source"):
        _charger_modifie(
            tmp_path,
            lambda b: b["models"]["modeles"]["claude-opus-5-5"].__setitem__("fin_donnees_entrainement", "2026-01-01"),
        )


def test_modele_utilise_sans_fiche_refuse(tmp_path: Path) -> None:
    with pytest.raises(ValidationError, match="sans fiche"):
        _charger_modifie(tmp_path, lambda b: b["models"]["critique"].__setitem__("modele", "claude-x"))


def test_delai_llm_borne_a_60s(tmp_path: Path) -> None:
    with pytest.raises(ValidationError):
        _charger_modifie(tmp_path, lambda b: b["budget"]["api_llm"].__setitem__("delai_max_secondes", 120))


def test_live_exige_variable_environnement(tmp_path: Path) -> None:
    passe_live = lambda b: b["risk"].__setitem__("mode", "LIVE")
    with pytest.raises(ConfigIncoherente, match="R8"):
        _charger_modifie(tmp_path, passe_live, env={})
    # avec la variable, la config est acceptée (la porte et la confirmation manuelle sont vérifiées ailleurs)
    _charger_modifie(tmp_path, passe_live, env={"TRADING_LIVE_CONFIRM": "OUI_JE_CONFIRME"})


def test_dossier_config_complet() -> None:
    for nom in FICHIERS:
        assert (CONFIG_DIR / f"{nom}.yaml").is_file()
