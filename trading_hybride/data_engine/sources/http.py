"""Client HTTP minimal avec reprises (réseau instable = nouvelle tentative, jamais une donnée inventée)."""

from __future__ import annotations

import time

import requests


class Introuvable(Exception):
    """HTTP 404 : la ressource n'existe pas (ex. mois sans données)."""


def telecharger(url: str, *, user_agent: str = "trading-hybride-research", tentatives: int = 4,
                delai_initial: float = 2.0, timeout: float = 60.0,
                session: requests.Session | None = None) -> bytes:
    s = session or requests
    derniere: Exception | None = None
    for i in range(tentatives):
        try:
            r = s.get(url, headers={"User-Agent": user_agent}, timeout=timeout)
            if r.status_code == 404:
                raise Introuvable(url)
            r.raise_for_status()
            return r.content
        except Introuvable:
            raise
        except requests.RequestException as exc:
            derniere = exc
            time.sleep(delai_initial * (2**i))
    raise RuntimeError(f"échec du téléchargement après {tentatives} tentatives : {url}") from derniere
