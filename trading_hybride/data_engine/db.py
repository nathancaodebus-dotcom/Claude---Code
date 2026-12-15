"""Accès DuckDB en lecture aux données transformées (Parquet). Aucun serveur (section 3.2)."""

from __future__ import annotations

from pathlib import Path

import duckdb

from data_engine.store import DATA_DIR


def connecter(racine: Path = DATA_DIR) -> duckdb.DuckDBPyConnection:
    """Connexion en mémoire avec une vue par profil : crypto_4h, etf_1d, reference_1d.

    Chaque vue ajoute une colonne `actif` (nom du fichier).
    """
    con = duckdb.connect(":memory:")
    for profil in ("crypto_4h", "etf_1d", "reference_1d"):
        dossier = racine / "processed" / profil
        if any(dossier.glob("*.parquet")):
            motif = str(dossier / "*.parquet").replace("'", "''")
            con.execute(
                f"CREATE VIEW {profil} AS SELECT regexp_extract(filename, '([^/]+)\\.parquet$', 1) AS actif, * "
                f"EXCLUDE (filename) FROM read_parquet('{motif}', filename = true)"
            )
    return con
