"""Chargement de config/*.yaml, validation Pydantic et empreinte SHA-256.

Usage :
    python -m config.loader          # valide la configuration et affiche son empreinte
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

import yaml

from config.schema import AppConfig, ConfigIncoherente

CONFIG_DIR = Path(__file__).resolve().parent
FICHIERS = ("risk", "costs", "strategy", "assets", "models", "budget", "backtest", "gates", "data")
VAR_LIVE = "TRADING_LIVE_CONFIRM"


def lire_brut(dossier: Path = CONFIG_DIR) -> dict[str, Any]:
    brut: dict[str, Any] = {}
    for nom in FICHIERS:
        with (dossier / f"{nom}.yaml").open(encoding="utf-8") as f:
            brut[nom] = yaml.safe_load(f)
    return brut


def empreinte(brut: dict[str, Any]) -> str:
    """SHA-256 de la configuration canonique (clés triées) : citée par chaque résultat et ligne du registre."""
    canon = json.dumps(brut, sort_keys=True, default=str, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


def charger(dossier: Path = CONFIG_DIR, env: dict[str, str] | None = None) -> tuple[AppConfig, str]:
    """Valide toute la configuration. Lève ConfigIncoherente / ValidationError : le programme ne démarre pas."""
    env = dict(os.environ) if env is None else env
    brut = lire_brut(dossier)
    cfg = AppConfig.model_validate(brut)
    if cfg.risk.mode == "LIVE" and env.get(VAR_LIVE) != "OUI_JE_CONFIRME":
        # R8 : LIVE exige la variable d'environnement. La confirmation manuelle et la porte
        # validée sont contrôlées par le module execution/ (phase 6).
        raise ConfigIncoherente(f"mode LIVE refusé : variable {VAR_LIVE} absente ou incorrecte (R8)")
    return cfg, empreinte(brut)


def main() -> int:
    try:
        cfg, h = charger()
    except Exception as exc:  # noqa: BLE001 - message clair puis code de sortie non nul
        print(f"CONFIGURATION REFUSÉE : {exc}", file=sys.stderr)
        return 1
    print(f"Configuration valide. mode={cfg.risk.mode} empreinte={h}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
