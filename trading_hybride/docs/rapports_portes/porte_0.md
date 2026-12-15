# Porte 0 : VALIDÉE

Date : 2026-12-15. Validation écrite du propriétaire : « Porte 0 validée avec tes propositions, passe à la phase 1 ».
Documents validés : `docs/hypothese_01.md`, `docs/criteres_portes.md`, `docs/plan_phases_1_2.md`, `config/*.yaml` (empreinte de référence ci-dessous).

## Décisions retenues (propositions de `docs/points_ouverts_phase0.md`)
| Point | Décision |
|---|---|
| P1 | Limite de perte journalière = niveau 1 (2,5 % / 24 h). |
| P2 | Ordre 2a < 2b < 4 contrôlé ; chaque niveau sur sa propre base. |
| P3 | `R = quantité × (prix d'entrée − stop initial)`, coûts exclus. Résultat net en R = (PnL − coûts) / R. |
| P4 | Premier test crypto au 2020-03-01 (BTC) ; actifs du panier : échauffement EMA + 24 mois. |
| P5 | Sélection par profil et par fenêtre sur l'espérance nette en R ; clôture forcée à la frontière. |
| P6 | L'essai antérieur (rotation momentum) compte : 19 essais au départ. Variance des Sharpe sur les 18 essais H01. |
| P7 | Critères 2c/2d inchangés ; référence à volatilité égale publiée à titre d'information seulement. |
| P8 | Rendement total ETF recalculé : prix bruts + dividendes nets de 15 % de retenue (taux à vérifier en 8.1). |
| P9 | Taux sans risque T-bill 3 mois et USD/CHF ajoutés (sources : voir porte 1). |
| P10 | Le mot du broker pour clôturer est autorisé uniquement dans l'adaptateur de broker (phase 3). |
| P11 | Panier crypto : top 10 */USDT par volume en USDT sur les 30 jours précédant le 2020-01-01, hors BTC, stablecoins et jetons à levier, paires retirées incluses. Liste ETF de `config/assets.yaml`. |
| P13 | Capital prévu : **non fourni** ; reste à fixer avant la phase 4 (choix du modèle) et au plus tard avant la phase 6. |
| P14 | Recalibration du niveau 3 par bootstrap en phase 3 ; 2b et 4 jamais relevés. |
| P16 | Règle de coût appliquée à l'identique en backtest, taux de rejet publié. |
| P17 | `risque_ouvert = Σ quantité × max(0, prix d'entrée − stop) + coûts de sortie`. |
| P18 | Taille et limites (`risk/sizing.py`, `risk/limits.py`) écrites en phase 2. |
| P21 | Données téléchargées depuis l'environnement cloud, dont l'accès réseau a été élargi aux sources publiques. |

Empreinte de la configuration après application des décisions : voir le commit qui contient ce fichier (`python -m config.loader`).
