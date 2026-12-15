"""Conventions vérifiées automatiquement sur tout le code Python du projet.

- Le terme SELL est interdit (section 2) : il confond clôture et vente à découvert.
- Aucun identifiant de modèle LLM en dur dans le code : il vit dans config/models.yaml (6.2).
"""

from __future__ import annotations

import re
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
EXCLUS = {"tests", ".venv", "build"}


def _fichiers_code() -> list[Path]:
    return [
        p for p in RACINE.rglob("*.py")
        if not (set(p.relative_to(RACINE).parts) & EXCLUS)
    ]


def test_aucun_sell() -> None:
    motif = re.compile(r"\bsell\b", re.IGNORECASE)
    fautifs = [str(p) for p in _fichiers_code() if motif.search(p.read_text(encoding="utf-8"))]
    assert not fautifs, f"terme SELL interdit dans : {fautifs}"


def test_aucun_identifiant_modele_en_dur() -> None:
    motif = re.compile(r"claude-(opus|sonnet|haiku|fable)-\d")
    fautifs = [str(p) for p in _fichiers_code() if motif.search(p.read_text(encoding="utf-8"))]
    assert not fautifs, f"identifiant de modèle en dur dans : {fautifs}"
