# CLAUDE.md : système de trading hybride (V2.1)

Stratégie quantitative déterministe, avec un LLM qui sert seulement de filtre de réduction du risque.
Chaque brique doit prouver son utilité avant que la suivante soit construite.
La préservation du capital et l'honnêteté des mesures passent avant la performance affichée.

**Phase en cours : PHASE 1 (données).** Porte 0 validée le 2026-12-15 (`docs/rapports_portes/porte_0.md`).
Tant que la porte 1 n'est pas validée par écrit, n'écrire aucun code de stratégie, de backtest, d'agent ni d'exécution.

## Façon de travailler
- Le projet avance par phases. Chaque phase finit par une PORTE : s'arrêter, présenter les résultats, attendre une validation écrite.
- Une porte échouée est un résultat valable. Ne jamais modifier un critère après avoir vu les résultats.
- Si une règle paraît fausse, contradictoire ou irréalisable, le dire avant de coder. Ne pas inventer de contournement.
- Toujours distinguer ce qui est vérifié (test exécuté) de ce qui est supposé.

## Règles non négociables
- **R1** : le LLM ne produit AUCUN chiffre utilisé par l'exécution (prix, stop, objectif, taille, levier, multiplicateur). Il choisit seulement APPROVE / REDUCE / VETO, que le code traduit en 1.0 / 0.5 / 0.
- **R2** : le LLM ne peut que réduire le risque. Il ne peut ni créer un trade, ni agrandir une position, ni retarder une sortie.
- **R3** : un VETO est définitif pour son signal. Aucune exception.
- **R4** : sorties et stops ne dépendent jamais du LLM. Si l'API est en panne, les positions restent protégées.
- **R5** : entrée en échec fermé. Une réponse LLM absente, invalide, refusée ou hors délai donne NO_TRADE (bras avec LLM).
- **R6** : aucune donnée future. Décision sur bougie clôturée à T, exécution au plus tôt à l'ouverture de T+1, slippage inclus.
- **R7** : le backtest d'un LLM sur une période antérieure à la fin de son entraînement n'est JAMAIS une preuve.
- **R8** : mode par défaut PAPER. LIVE exige la variable `TRADING_LIVE_CONFIRM`, une confirmation manuelle et une porte validée.
- **R9** : critères des portes et liste des essais écrits AVANT les tests, versionnés dans Git (`docs/criteres_portes.md`, `config/gates.yaml`, `docs/journal_essais.md`).
- **R10** : aucune règle de trading ne se modifie toute seule. Toute évolution passe par une nouvelle validation et l'accord écrit du propriétaire.

Actions autorisées : `OPEN_LONG`, `HOLD`, `CLOSE`, `NO_TRADE`.
**Le terme SELL est interdit dans le code** (test `tests/test_conventions.py`).

## Portes
| Porte | Condition (détail : `docs/criteres_portes.md`) |
|---|---|
| 0 | Plan et critères validés par écrit |
| 1 | Données complètes, contrôlées, reproductibles ; tests verts |
| 2 | Stratégie sans LLM : 8 critères (4.5), tous requis. ÉCHEC = ARRÊT |
| 3 | Registre intact, 30 jours sans erreur inexpliquée, tests de pannes OK, écarts d'exécution mesurés |
| 4 | Stabilité du Critique d'au moins 90 %, tous les cas d'échec traités, budget respecté |
| 5 | LLM conservé seulement si B > A (IC 95 %), B > 95 % de C, B > D, sur 200 signaux et 6 mois PROPRES |
| Phase 6 | Portes 2 et 3, 6 mois de PAPER, 200 signaux, points 8.1 vérifiés, départ à 25 % du capital |

Critères d'abandon : 3 hypothèses rejetées, niveau 4 atteint, ou coût annuel supérieur à 2 % du capital engagé.

## Conventions
- Python 3.12+, dépendances figées (`==`) dans `pyproject.toml`. Typage strict (mypy), ruff.
- Toute valeur chiffrée vient de `config/*.yaml`, validé par Pydantic (`config/schema.py`). Clé inconnue = refus.
- Identifiants de modèles LLM uniquement dans `config/models.yaml`, jamais dans le code.
- Horodatage UTC partout. Distinguer l'heure de clôture d'une bougie et l'heure à laquelle elle devient disponible.
- Données brutes immuables (Parquet), avec source, date de téléchargement et SHA-256. Chaque résultat cite l'empreinte des données et de la configuration.
- Un seul moteur événementiel pour BACKTEST, PAPER et LIVE ; seul l'adaptateur de broker change.
- Taille de position : risque fixe fractionnaire. Ne pas l'appeler « Kelly ».
- Tout graphique d'un LLM sur données anciennes porte la mention « NON PROBANT - MÉMOIRE DU MODÈLE ».
- Aucun secret ni numéro de compte dans le dépôt, les journaux ou le registre.

## Interdictions
- Pas de vente à découvert, pas de levier, pas de dérivés. Pas d'objectif de gain fixe en V1.
- Pas de nouvelle combinaison de paramètres, de nouvel indicateur ni de nouvel actif tradé sans accord écrit (chacun compte comme un essai).
- Pas de coupe-circuit fondé sur le taux de réussite des 20 derniers trades.
- Pas de reconstitution d'un sentiment ou d'actualités passés.
- Ne jamais présenter le marché haussier crypto de 2017 comme du hors échantillon.
- Ne jamais ouvrir la période sous clé (12 derniers mois) avant la fin de la phase 2, et une seule fois.
- Pas de `temperature`, `top_p` ni `top_k` dans les appels à l'API Claude.

## Commandes
```bash
python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/python -m config.loader      # valide la configuration et affiche son empreinte
.venv/bin/pytest                       # tests
.venv/bin/ruff check . && .venv/bin/mypy config data_engine
.venv/bin/python -m data_engine.pipeline telecharger   # bruts immuables (Binance archives, Yahoo)
.venv/bin/python -m data_engine.pipeline construire    # contrôles qualité + data/processed + empreintes
.venv/bin/python -m data_engine.pipeline verifier      # empreintes des bruts
```

## Données (phase 1)
- `data/raw/` (hors Git) : octets reçus, lecture seule, jamais réécrits. `data/manifest/*.jsonl` (versionné) : SHA-256, URL, date.
- `data/anomalies_resolues.yaml` : seule façon de lever une anomalie, toujours justifiée. Aucune correction silencieuse.
- Binance : archives data.binance.vision (l'API renvoie 451 depuis le cloud). Horodatages en µs depuis 2025.
- Yahoo : `close` ajusté des splits seulement ; le rendement total est recalculé avec dividendes nets de 15 %.
