# Critères des portes

Statut : **ÉCRIT AVANT TOUT TEST (R9), en attente de validation (porte 0).** Version 1, 2026-12-15.
Copie exécutable des seuils : `config/gates.yaml`. Les deux fichiers sont versionnés ensemble.
Toute modification après la porte 0 exige un commit dédié daté, une justification écrite et l'accord du propriétaire,
**et jamais après avoir vu un résultat concerné**.

Règle générale : tous les critères d'une porte sont requis. Un seul échec = porte échouée. Le rapport l'annonce dès sa première ligne.

---

## Porte 0 : cadrage
- [ ] Le propriétaire a validé par écrit : ce plan, `docs/hypothese_01.md`, ce document et les réponses aux points de `docs/points_ouverts_phase0.md`.

## Porte 1 : données
1. BTC/USDT 4h depuis la première bougie Binance, SPY 1d ajusté (dividendes et splits) ; panier d'observation gelé (`gele_le` renseigné), avec la date de cotation de chaque actif lue dans les données.
2. Données brutes immuables, chaque fichier avec source, date de téléchargement et SHA-256 dans un manifeste versionné.
3. Contrôles automatiques passés, ou anomalies listées et résolues : trous, doublons, prix nuls ou négatifs, OHLC incohérents, écarts aberrants, bougie incomplète, séances ETF conformes au calendrier NYSE.
4. SPY contrôlé contre une seconde source : écart de rendement total annuel inférieur à 0,5 point de pourcentage chaque année, sinon écart expliqué.
5. Reproductibilité : un second téléchargement complet produit les mêmes empreintes pour toutes les bougies clôturées, ou les différences sont expliquées.
6. Tests verts, dont le test anti-données futures sur les indicateurs.

## Porte 2 : stratégie sans LLM (section 4.5)

### Définitions communes (fixées avant les tests)
- **Hors échantillon (HE)** : concaténation des fenêtres de test du walk-forward (`config/backtest.yaml`). Sur chaque fenêtre, et pour chaque profil (crypto 4h, ETF 1d), la combinaison (N, k) utilisée est celle qui maximise l'espérance nette en R sur la fenêtre d'apprentissage, **tous actifs du profil réunis** (tradés + panier). En cas d'égalité, on prend le N le plus grand puis le k le plus grand.
- Frontière apprentissage/test : les trades ouverts sont clôturés de force à la fin de chaque fenêtre de test, au prix d'ouverture de la bougie suivante, coûts inclus.
- La période sous clé (12 derniers mois) est **exclue** de tout ce qui suit. Elle est ouverte une seule fois après le verdict, comme contrôle de cohérence.
- **Trade** : un aller-retour complet, sur un actif tradé ou du panier, résultat net exprimé en R (`docs/hypothese_01.md`, §2).
- **Portefeuille** : BTC et SPY seuls, sur un capital commun, taille de position selon la section 7.2 et limites de `config/risk.yaml`, y compris le niveau 2a (risque divisé par deux) et le niveau 2b (arrêt des entrées). Cash rémunéré au taux sans risque. Rendements journaliers en USD.
- **Référence portefeuille** : 50/50 BTC/SPY rééquilibré chaque mois, mêmes dates, mêmes conventions de cash et de dividendes.
- **Sharpe** : rendements journaliers en excès du taux sans risque, annualisés avec √365 (la crypto cote tous les jours ; les ETF portent 0 les jours de fermeture).
- **Bootstrap par blocs** : 10 000 tirages, blocs de 20 jours calendaires communs à tous les actifs, graine fixe. Chaque trade est rattaché au bloc de sa date d'entrée.
- La décision se prend en **USD**. Le CHF est publié à titre d'information.

### Critères (tous requis)
| | Critère | Mesure exacte |
|---|---|---|
| a | Assez de trades | ≥ 100 trades HE (tradés + panier) |
| b | Espérance significativement positive | borne basse de l'IC unilatéral à 95 % (bootstrap par blocs) de l'espérance nette en R > 0 |
| c | Meilleur Sharpe | Sharpe net du portefeuille ≥ Sharpe de la référence 50/50, sur la même période HE commune à BTC et SPY |
| d | Perte maximale plus faible | perte maximale du portefeuille < celle de la référence 50/50 |
| e | Résiste aux coûts | espérance nette en R (estimation ponctuelle) > 0 avec tous les coûts multipliés par 2 |
| f | Pas de réglage miracle | espérance nette HE > 0 pour au moins 7 des 9 combinaisons, chacune appliquée à toutes les fenêtres de test et tous les actifs, pour **chaque** profil |
| g | Sharpe dégonflé | probabilité DSR (Bailey et López de Prado, 2014) ≥ 0,95 sur les rendements journaliers du portefeuille. Nombre d'essais = toutes les lignes de `docs/journal_essais.md` à la date du calcul (au moins 18 + l'essai antérieur) ; variance des Sharpe entre essais calculée sur ces essais |
| h | Ne dépend pas de 2 trades | somme des résultats nets en R > 0 après retrait des 2 meilleurs trades HE |

Également publié, sans être un critère : les mêmes mesures par actif, par année, par régime, et pour chaque combinaison.

## Porte 3 : risque, PaperBroker, temps réel
1. Chaîne du registre vérifiée intacte ; état reconstruit depuis le registre identique à l'état SQLite et au PaperBroker.
2. 30 jours calendaires consécutifs de fonctionnement en temps réel sans erreur non expliquée (une erreur expliquée est consignée comme événement dans le registre).
3. Tous les tests de pannes de la section 9 verts.
4. Écarts d'exécution PAPER contre backtest mesurés et publiés : prix, horaires, signaux identiques sur les mêmes bougies.
5. Coupe-circuits recalibrés avec la distribution réelle des trades HE de la phase 2, sans jamais relever les niveaux 2b et 4.

## Porte 4 : agent Critique
1. Stabilité : 30 situations posées 5 fois chacune ; part des verdicts différents du verdict majoritaire ≤ 10 %.
2. Tous les cas d'échec testés et résolus en NO_TRADE sans effet sur les sorties : réponse invalide, refus, max_tokens, délai dépassé, budget épuisé, titre piégé, REDUCE ou VETO sans evidence_ids valide.
3. Budget mensuel respecté en simulation sur la fréquence de signaux mesurée en phase 2.
4. Test de mémoire (5.4) sur au moins 100 situations publié, avec la mention « NON PROBANT - MÉMOIRE DU MODÈLE ».
5. Dates des modèles (5.5) renseignées avec leur source, ou marquées inconnues.
6. Test automatique du mode aveugle vert.

## Porte 5 : expérience A/B/C/D (section 5.3)
Seuls les signaux au statut PROPRE (5.5) sont comptés. Une seule analyse, à la date prévue, fixée par écrit au début de la phase 5.
| | Critère |
|---|---|
| a | ≥ 200 signaux clôturés ET ≥ 6 mois de temps réel |
| b | B − A en résultat net par signal (coût API inclus), apparié : borne basse de l'IC unilatéral à 95 % (bootstrap par blocs) > 0 |
| c | Résultat de B > centile 95 des tirages du bras C (≥ 1 000 tirages, mêmes proportions APPROVE / REDUCE / VETO) |
| d | Résultat net de B > résultat net de D |

Échec = on garde la stratégie seule. Ce n'est pas un échec du projet.

## Conditions de la phase 6 (argent réel)
Portes 2 et 3 franchies ; au moins 6 mois de PAPER et 200 signaux clôturés pour la version retenue ; espérance nette positive, sans alerte de niveau 3 ; points 8.1 vérifiés avec leurs sources ; somme que le propriétaire peut perdre en totalité. Départ à 25 % du capital prévu pendant au moins 3 mois.

## Critères d'abandon du projet
3 hypothèses rejetées ; niveau 4 atteint ; ou coût annuel (API, données, serveur) supérieur à 2 % du capital engagé.
