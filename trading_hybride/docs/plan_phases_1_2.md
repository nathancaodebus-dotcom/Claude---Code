# Plan détaillé : phases 1 et 2

Statut : proposition, en attente de la porte 0. Aucun code de ces phases n'est écrit.

## PHASE 1 : données (`data_engine/`)

### Modules
| Fichier | Rôle |
|---|---|
| `sources/binance_archive.py` | Bougies 4h depuis data.binance.vision (archives mensuelles ZIP + CHECKSUM officiel), y compris les paires retirées. Complément récent via l'API publique CCXT. |
| `sources/yahoo.py` | ETF 1d : prix **bruts**, dividendes, splits (yfinance). USD/CHF et ^IRX en contrôle croisé. |
| `sources/fred.py` | DTB3 (taux sans risque) et DEXSZUS (USD/CHF). CSV public. |
| `sources/second_source.py` | Seconde source ETF (Stooq ou Tiingo, P22). |
| `store.py` | Écriture immuable : `data/raw/<source>/<symbole>/<horodatage>.parquet` + manifeste JSON (source, URL, date de téléchargement, SHA-256, nombre de lignes). Jamais d'écrasement. Lecture via DuckDB. |
| `manifest.py` | Empreinte d'un jeu de données = SHA-256 des empreintes de fichiers triées. Citée par chaque résultat. |
| `calendars.py` | Calendrier XNYS (`exchange-calendars`) : jours fériés, demi-séances, heure d'été. Crypto : grille UTC continue de 4h. Champ `disponible_a` (heure à laquelle la bougie peut être utilisée) distinct de `cloture_a`. |
| `quality.py` | Contrôles : trous (par rapport au calendrier), doublons, prix ≤ 0, OHLC incohérents (H < max(O,C), etc.), rendements aberrants (\|r\| > seuil par classe, puis revue manuelle), volume nul, bougie incomplète (la bougie en cours est toujours exclue). Produit un rapport ; une anomalie non résolue = drapeau `entrees_bloquees` par actif. |
| `total_return.py` | Rendement total SPY et ETF à partir des prix bruts + dividendes nets de retenue (P8). |
| `universe.py` | Règle du panier crypto à date fixe (P11) : calcul du top 10 par volume, à partir des archives. Produit la liste à geler. |
| `indicators.py` | EMA, ATR (Wilder), plus haut glissant des N bougies **précédentes**, volatilité réalisée, corrélation glissante. Fonctions pures, causales, sans autre dépendance que numpy/pandas. |

### Tests de la phase 1
- **Anti-données futures** (indicateurs) : pour T aléatoire, modifier toutes les bougies après T ne change aucune valeur ≤ T. Tests de propriétés avec hypothesis.
- Indicateurs contre des valeurs calculées à la main sur de petites séries (EMA, ATR Wilder, plus haut excluant T).
- Contrôles qualité : chaque type d'anomalie injectée est détecté ; une série propre passe.
- Immuabilité : réécrire un fichier brut existant échoue ; la modification d'un octet change l'empreinte.
- Calendrier : 2020-11-27 (demi-séance), 2025-01-09 (fermeture exceptionnelle), changements d'heure d'été.
- Reproductibilité : deux exécutions sur les mêmes fichiers bruts → mêmes empreintes de données transformées.

### Livrables de la porte 1
Rapport `docs/rapports_portes/porte_1.md` : couverture par actif (première et dernière bougie, nombre de trous), anomalies et résolutions, écart SPY entre les deux sources par année, liste du panier proposée pour gel, empreintes.

### Risques de la phase 1
Accès réseau (P21) ; archives Binance incomplètes pour certaines paires retirées ; Yahoo modifie parfois l'historique des dividendes (d'où l'empreinte à chaque téléchargement) ; fermetures exceptionnelles de la NYSE absentes du calendrier.

---

## PHASE 2 : stratégie sans LLM et backtest

### Modules
| Fichier | Rôle |
|---|---|
| `strategy/types.py` | `Action` = OPEN_LONG / HOLD / CLOSE / NO_TRADE ; `Signal` (id déterministe = hash(actif, profil, paramètres, horodatage de la bougie)). |
| `strategy/breakout.py` | H01 : décision à partir de bougies clôturées uniquement. Ne connaît ni le broker, ni le mode. |
| `risk/sizing.py` | Formule 7.2, arrondi vers le bas au pas du broker, taille minimale. |
| `risk/limits.py` | Distance minimale du stop, coût maximal en R, plafonds de position, d'exposition et de risque ouvert (P17), facteur de corrélation, facteur de drawdown (2a). |
| `backtest/engine.py` | Moteur **événementiel** unique : boucle sur les horodatages `disponible_a` fusionnés de tous les actifs. Étapes : stops → signaux → risque → ordres pour T+1. Adaptateur `SimBroker` (ouverture T+1 + slippage, gap = exécution à l'ouverture, issue la plus défavorable si ambiguïté, pas de quantité). C'est le même moteur que celui de PAPER en phase 3. |
| `backtest/costs.py` | Coûts de `config/costs.yaml`, multiplicateur de stress. |
| `backtest/walk_forward.py` | Fenêtres (P4, P5), sélection sur l'apprentissage, clôture forcée à la frontière, exclusion de la période sous clé (avec garde : toute lecture de cette période lève une erreur, sauf avec le drapeau `--ouvrir-sous-cle`, qui s'inscrit dans le journal et ne s'exécute qu'une fois). |
| `backtest/benchmarks.py` | Les 3 références (1.5), cash au taux sans risque, USD et CHF. |
| `backtest/stats.py` | Mesures 4.4, bootstrap par blocs de temps communs, DSR, régimes descriptifs causaux. |
| `backtest/trials.py` | Journal des essais, écrit **avant** chaque exécution. |
| `backtest/gate2.py` | Évaluation mécanique des 8 critères depuis `config/gates.yaml`. Le verdict est en première ligne. |
| `reports/html.py` | Rapport statique (jinja2 + plotly) : équité contre les références, drawdown, trades sur graphique, tableaux 4.4, verdict. |

### Tests de la phase 2
- Anti-données futures sur le moteur complet : modifier les bougies après T → décisions identiques jusqu'à T.
- **Stratégie témoin** : entrées aléatoires sur une marche aléatoire sans tendance (10 000 trajectoires) → espérance ≈ −coût moyen, à l'intérieur d'un intervalle de tolérance fixé à l'avance. Sinon, le moteur est faux.
- **Stratégie à avantage injecté** : marché simulé avec tendance connue → le moteur retrouve un résultat positif (contrôle de sensibilité).
- Taille : les deux cas de 7.2 exactement (0,02293 BTC ; rejet du stop à 0,3 %) + tests de propriétés (aucune taille ne dépasse un plafond, quantité toujours ≥ 0 et multiple du pas, risque réalisé au stop ≤ budget).
- Exécution : gap sous le stop → exécution à l'ouverture ; bougie qui touche l'entrée et le stop → issue défavorable ; stop qui ne descend jamais.
- Parité préparatoire : le même flux de bougies, rejoué bougie par bougie (simulation du temps réel), donne les mêmes signaux et tailles qu'en lot.
- Contrôle croisé indépendant du résultat agrégé avec VectorBT, ou avec une implémentation vectorisée minimale (contrôle, pas preuve).
- Statistiques : DSR et bootstrap vérifiés sur des cas de référence publiés ou calculés à la main ; espérance du bootstrap ≈ moyenne de l'échantillon.

### Ordre de travail
1. Indicateurs et types → 2. Taille et limites → 3. Moteur + SimBroker + stratégie témoin (le moteur doit passer le témoin **avant** de voir H01) → 4. Walk-forward + références + stats → 5. Inscription des 18 essais → 6. Une seule exécution complète → 7. Rapport et verdict → 8. Ouverture de la période sous clé (une fois).

### Risques de la phase 2
- **Tentation d'itérer** après le premier résultat : interdit. Toute nouvelle exécution est un nouvel essai inscrit.
- Erreurs d'alignement temporel 4h/1d dans le portefeuille commun (BTC 24/7, SPY en séance) : tests dédiés.
- Faible nombre de trades par fenêtre : la sélection sur l'apprentissage est bruitée (d'où la mise en commun par profil).
- Recalcul du calendrier : la fréquence réelle de trades est mesurée, et le calendrier des phases 3 à 5 est recalculé dans le rapport.
