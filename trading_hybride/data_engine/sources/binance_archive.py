"""Bougies spot Binance depuis les archives publiques data.binance.vision (section 3.1).

Pourquoi les archives et pas l'API : api.binance.com renvoie HTTP 451 depuis l'environnement cloud,
et les archives contiennent aussi les paires retirées de la cote (biais du survivant, P11).

- Mois complets : `data/spot/monthly/klines/<SYM>/<tf>/<SYM>-<tf>-YYYY-MM.zip` + `.CHECKSUM` (SHA-256 officiel).
- Mois en cours : fichiers journaliers `data/spot/daily/klines/...-YYYY-MM-DD.zip`.
- Chaque ZIP est vérifié contre son CHECKSUM avant d'être stocké tel quel (immuable).
- Depuis 2025, les horodatages des archives spot sont en MICROSECONDES (avant : millisecondes). Géré ici.
"""

from __future__ import annotations

import datetime as dt
import io
import re
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pandas as pd

from data_engine.sources.http import Introuvable, telecharger
from data_engine.store import RawStore, sha256_octets

SOURCE = "binance_archive"
COLONNES = ["open_time", "open", "high", "low", "close", "volume", "close_time",
            "quote_volume", "trades", "taker_base", "taker_quote", "ignore"]
DUREES = {"4h": pd.Timedelta(hours=4), "1d": pd.Timedelta(days=1)}


class ChecksumInvalide(RuntimeError):
    pass


def _ns_depuis_epoch(v: np.ndarray) -> np.ndarray:
    """Convertit des horodatages ms ou µs (détection par ordre de grandeur) en ns."""
    v = v.astype("int64")
    return np.where(v > 10**14, v * 1_000, v * 1_000_000)


def parser_zip(contenu: bytes) -> pd.DataFrame:
    """ZIP d'archive -> DataFrame indexé par `ouverture_a` (UTC). Tolère une ligne d'en-tête."""
    with zipfile.ZipFile(io.BytesIO(contenu)) as z:
        noms = [n for n in z.namelist() if n.endswith(".csv")]
        if len(noms) != 1:
            raise ValueError(f"archive inattendue : {z.namelist()}")
        texte = z.read(noms[0]).decode()
    lignes = [ligne for ligne in texte.splitlines() if ligne and ligne[0].isdigit()]
    if not lignes:
        return pd.DataFrame(columns=COLONNES[1:6]).rename_axis("ouverture_a")
    df = pd.read_csv(io.StringIO("\n".join(lignes)), header=None, names=COLONNES)
    ouverture = pd.to_datetime(_ns_depuis_epoch(df["open_time"].to_numpy()), utc=True)
    out = df[["open", "high", "low", "close", "volume", "quote_volume", "trades"]].astype("float64")
    out.index = pd.DatetimeIndex(ouverture, name="ouverture_a")
    return out


def _verifier_checksum(contenu: bytes, checksum_txt: bytes, nom: str) -> None:
    attendu = checksum_txt.decode().split()[0].strip().lower()
    if sha256_octets(contenu) != attendu:
        raise ChecksumInvalide(f"{nom} : SHA-256 différent du CHECKSUM officiel")


class BinanceArchive:
    def __init__(self, store: RawStore, base_url: str, listing_url: str) -> None:
        self.store = store
        self.base_url = base_url.rstrip("/")
        self.listing_url = listing_url.rstrip("/")

    # -------------------------------------------------------------- inventaire
    def lister(self, prefixe: str, delimiteur: str | None = "/") -> tuple[list[str], list[str]]:
        """Liste S3 (clés, sous-dossiers) sous un préfixe, pagination incluse."""
        cles: list[str] = []
        dossiers: list[str] = []
        marqueur = ""
        ns = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
        while True:
            url = f"{self.listing_url}?prefix={prefixe}&marker={marqueur}"
            if delimiteur:
                url += f"&delimiter={delimiteur}"
            racine = ET.fromstring(telecharger(url))
            cles += [e.text or "" for e in racine.findall("s3:Contents/s3:Key", ns)]
            dossiers += [e.text or "" for e in racine.findall("s3:CommonPrefixes/s3:Prefix", ns)]
            if (racine.findtext("s3:IsTruncated", default="false", namespaces=ns)) != "true":
                return cles, dossiers
            marqueur = racine.findtext("s3:NextMarker", default="", namespaces=ns) or (cles or dossiers)[-1]

    def symboles(self) -> list[str]:
        _, dossiers = self.lister("data/spot/monthly/klines/")
        return sorted(d.rstrip("/").rsplit("/", 1)[-1] for d in dossiers)

    def mois_disponibles(self, symbole: str, tf: str) -> list[str]:
        cles, _ = self.lister(f"data/spot/monthly/klines/{symbole}/{tf}/")
        motif = re.compile(rf"{symbole}-{tf}-(\d{{4}}-\d{{2}})\.zip$")
        return sorted(m.group(1) for c in cles if (m := motif.search(c)))

    # -------------------------------------------------------------- téléchargement
    def _recuperer(self, chemin_distant: str) -> bytes:
        """Télécharge (ou relit) un ZIP vérifié par CHECKSUM, stocké une seule fois."""
        relatif = chemin_distant.removeprefix("data/spot/")
        if self.store.existe(SOURCE, relatif):
            return self.store.lire(SOURCE, relatif)
        url = f"{self.base_url}/{chemin_distant}"
        contenu = telecharger(url)
        _verifier_checksum(contenu, telecharger(url + ".CHECKSUM"), chemin_distant)
        self.store.ecrire(SOURCE, relatif, contenu, url)
        return contenu

    def mensuel(self, symbole: str, tf: str, mois: str) -> bytes:
        return self._recuperer(f"data/spot/monthly/klines/{symbole}/{tf}/{symbole}-{tf}-{mois}.zip")

    def journalier(self, symbole: str, tf: str, jour: dt.date) -> bytes:
        return self._recuperer(f"data/spot/daily/klines/{symbole}/{tf}/{symbole}-{tf}-{jour.isoformat()}.zip")

    def historique(self, symbole: str, tf: str, jusqu_au: dt.date) -> pd.DataFrame:
        """Tous les mois archivés + les jours du mois en cours jusqu'à `jusqu_au` exclu."""
        morceaux = [parser_zip(self.mensuel(symbole, tf, m)) for m in self.mois_disponibles(symbole, tf)]
        dernier = morceaux[-1].index.max() if morceaux and len(morceaux[-1]) else None
        jour = (dernier + pd.Timedelta(days=1)).date() if dernier is not None else jusqu_au
        # Fichiers journaliers seulement pour combler la fin d'un actif encore coté (le mois
        # archivé le plus récent est le mois précédent). Une paire retirée s'arrête à son dernier mois.
        mois_precedent = (jusqu_au.replace(day=1) - dt.timedelta(days=1)).replace(day=1)
        if jour < mois_precedent:
            jour = jusqu_au
        while jour < jusqu_au:
            try:
                morceaux.append(parser_zip(self.journalier(symbole, tf, jour)))
            except Introuvable:
                pass  # jour pas encore publié ou sans échanges : le contrôle des trous le signalera
            jour += dt.timedelta(days=1)
        df = pd.concat(morceaux) if morceaux else parser_zip(b"")
        return df.sort_index()
