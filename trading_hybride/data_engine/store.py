"""Stockage immuable des données brutes, manifeste versionné et empreintes (section 3.2).

- Un fichier brut est écrit une seule fois, octets tels que reçus de la source.
  Réécrire le même chemin avec un contenu différent lève `DonneeImmuableError`.
- Chaque écriture ajoute une ligne au manifeste (`data/manifest/<source>.jsonl`, versionné dans Git) :
  chemin relatif, SHA-256, taille, URL, date de téléchargement UTC.
- Les données transformées (`data/processed/`) sont reconstruites de façon déterministe depuis les bruts ;
  leur empreinte est calculée sur le contenu (pas sur les octets Parquet, qui peuvent varier selon la version).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd

RACINE_PROJET = Path(__file__).resolve().parents[1]
DATA_DIR = RACINE_PROJET / "data"


class DonneeImmuableError(RuntimeError):
    """Tentative de modifier une donnée brute déjà enregistrée."""


@dataclass(frozen=True)
class EntreeManifeste:
    chemin: str
    sha256: str
    taille: int
    url: str
    telecharge_le: str


def sha256_octets(contenu: bytes) -> str:
    return hashlib.sha256(contenu).hexdigest()


def sha256_fichier(chemin: Path) -> str:
    h = hashlib.sha256()
    with chemin.open("rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


class RawStore:
    def __init__(self, racine: Path = DATA_DIR) -> None:
        self.racine = racine
        self.raw = racine / "raw"
        self.manifeste_dir = racine / "manifest"

    def chemin(self, source: str, relatif: str) -> Path:
        return self.raw / source / relatif

    def existe(self, source: str, relatif: str) -> bool:
        return self.chemin(source, relatif).is_file()

    def lire(self, source: str, relatif: str) -> bytes:
        return self.chemin(source, relatif).read_bytes()

    def ecrire(self, source: str, relatif: str, contenu: bytes, url: str,
               maintenant: dt.datetime | None = None) -> EntreeManifeste:
        """Écrit un fichier brut une seule fois. Même contenu = sans effet ; contenu différent = erreur."""
        cible = self.chemin(source, relatif)
        empreinte = sha256_octets(contenu)
        if cible.exists():
            existant = sha256_fichier(cible)
            if existant != empreinte:
                raise DonneeImmuableError(
                    f"{cible} existe déjà avec une autre empreinte ({existant[:12]} ≠ {empreinte[:12]})"
                )
            return self._entree_existante(source, relatif, empreinte, len(contenu), url)
        cible.parent.mkdir(parents=True, exist_ok=True)
        tmp = cible.with_suffix(cible.suffix + ".tmp")
        tmp.write_bytes(contenu)
        tmp.replace(cible)
        cible.chmod(0o444)  # lecture seule : protège contre une écriture accidentelle
        quand = (maintenant or dt.datetime.now(dt.UTC)).isoformat(timespec="seconds")
        entree = EntreeManifeste(f"{source}/{relatif}", empreinte, len(contenu), url, quand)
        self.manifeste_dir.mkdir(parents=True, exist_ok=True)
        with (self.manifeste_dir / f"{source}.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(entree), ensure_ascii=False, sort_keys=True) + "\n")
        return entree

    def _entree_existante(self, source: str, relatif: str, empreinte: str, taille: int,
                          url: str) -> EntreeManifeste:
        for e in self.manifeste(source):
            if e.chemin == f"{source}/{relatif}":
                return e
        return EntreeManifeste(f"{source}/{relatif}", empreinte, taille, url, "inconnu")

    def manifeste(self, source: str) -> list[EntreeManifeste]:
        p = self.manifeste_dir / f"{source}.jsonl"
        if not p.exists():
            return []
        return [EntreeManifeste(**json.loads(ligne)) for ligne in p.read_text(encoding="utf-8").splitlines() if ligne]

    def verifier(self, source: str) -> list[str]:
        """Recalcule l'empreinte de chaque fichier du manifeste. Retourne les écarts (vide = intact)."""
        ecarts = []
        for e in self.manifeste(source):
            p = self.raw / e.chemin
            if not p.exists():
                ecarts.append(f"absent : {e.chemin}")
            elif sha256_fichier(p) != e.sha256:
                ecarts.append(f"modifié : {e.chemin}")
        return ecarts


def empreinte_jeu(empreintes: list[str]) -> str:
    """Empreinte d'un jeu de données = SHA-256 de la liste triée des empreintes de ses fichiers."""
    return hashlib.sha256("\n".join(sorted(empreintes)).encode()).hexdigest()


def empreinte_dataframe(df: pd.DataFrame) -> str:
    """Empreinte de contenu, indépendante du format de fichier : CSV canonique (index inclus, 10 décimales)."""
    canon = df.sort_index().to_csv(float_format="%.10g", date_format="%Y-%m-%dT%H:%M:%S%z", lineterminator="\n")
    return hashlib.sha256(canon.encode()).hexdigest()
