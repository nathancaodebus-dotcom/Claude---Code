# Hypothèse 01 : suivi de tendance par cassure (H01-breakout-tendance)

Statut : **ÉCRITE AVANT TOUT TEST, en attente de validation (porte 0)**
Rédigée le 2026-12-15. Hypothèse n° 1 sur 3 au maximum pour tout le projet (section 4.3).
Paramètres exécutables : `config/strategy.yaml` (version 1).

## 1. Énoncé
Les grandes tendances ont tendance à se prolonger, parce que l'information et les flux d'investissement se diffusent lentement.
Une stratégie qui achète la cassure d'un plus haut, seulement au-dessus d'une moyenne longue, et sort sur un stop suiveur en ATR,
accepte beaucoup de petites pertes pour quelques gros gains. Elle fait mieux que l'achat-conservation à risque égal, nette de frais.

**Hypothèse nulle (celle qu'on cherche à rejeter)** : nette de frais, la stratégie n'a pas d'espérance positive et ne bat pas
l'achat-conservation en Sharpe.

**Prior honnête.** Cette hypothèse est connue de tous et peut ne plus rapporter. Un test antérieur d'une autre stratégie de
tendance (rotation mensuelle par momentum, ETF + crypto) a fait nettement moins bien que le S&P 500 depuis fin 2021.
Ce test antérieur compte comme un essai dans le calcul du Sharpe dégonflé (voir P6, `docs/points_ouverts_phase0.md`).
Avec une exposition moyenne attendue autour de 10 à 25 %, le critère 2c (Sharpe au moins égal à celui de l'achat-conservation)
est probablement le plus difficile. **Un échec à la porte 2 est un résultat probable et acceptable.**

## 2. Règles (100 % déterministes)
Notations : bougie clôturée à T ; `C_T` clôture ; `H_T` plus haut ; `O_{T+1}` ouverture suivante.

| | BTC et crypto du panier (4h) | SPY et ETF du panier (1d) |
|---|---|---|
| Moyenne longue | EMA 1200 (≈ 200 jours) | EMA 200 |
| ATR | 84 bougies (14 jours), Wilder | 14 bougies, Wilder |
| N (plus haut des N bougies **précédentes**, T exclue) | {60, 120, 180} | {20, 50, 100} |
| k (multiple d'ATR) | {2.5, 3.0, 3.5} | {2.5, 3.0, 3.5} |

- **Entrée (OPEN_LONG)** : `C_T > max(H_{T-N} … H_{T-1})` ET `C_T > EMA_T`, sans position ouverte sur l'actif.
  Ordre exécuté à `O_{T+1}` + slippage.
- **Stop initial** : `prix_entree_execute − k × ATR_T`. L'ATR est figé à la décision (T).
- **Stop suiveur** : après chaque bougie clôturée t, `stop = max(stop_précédent, plus_haut_depuis_entrée − k × ATR_t)`. Il ne descend jamais.
- **Sortie (CLOSE)** : dès que le prix touche le stop pendant une bougie. Si l'ouverture est déjà sous le stop (gap), exécution à
  l'ouverture. Si une même bougie permet deux issues, on retient la plus défavorable.
- **Pas d'objectif de gain fixe.**
- **Échauffement** : aucune décision tant que l'EMA n'a pas au moins `ema_longue` bougies d'historique (1200 bougies 4h, soit 200 jours ;
  200 séances pour les ETF).
- 9 combinaisons (N, k) par profil. Aucune autre sans accord écrit.

### Points de convention à valider (proposition)
1. Le stop suiveur est mis à jour sur la bougie clôturée et appliqué à partir de la bougie suivante (pas de mise à jour intra-bougie).
2. Le plus haut de référence du stop suiveur est le plus haut intra-bougie (`H`), pas la clôture.
3. **Définition du R** : `R = quantité × (prix_entree − stop_initial)`, coûts exclus. Le résultat net d'un trade en R vaut
   `(PnL − coûts) / R`. Avec ce choix, le cas 7.2 donne bien 0,09 R de coût (180 / 2000). Voir P3.

## 3. Ce qui est mesuré (section 4.4)
Espérance nette par trade en R avec intervalle de confiance (bootstrap par blocs de temps communs à tous les actifs), taux de réussite,
profit factor, Sharpe, Sortino, Calmar, perte maximale et sa durée, exposition moyenne, rotation, coûts totaux, résultats par année
et par régime, contribution des 5 meilleurs trades. Tout est publié en USD et en CHF, et refait avec des coûts doublés.

## 4. Références à battre (section 1.5)
1. Achat-conservation de chaque actif, dividendes inclus pour SPY (nets de la retenue à la source, voir P8).
2. Achat-conservation ramené à la volatilité de la stratégie, le reste en cash rémunéré au taux sans risque.
3. Panier 50/50 BTC/SPY rééquilibré chaque mois. **C'est la référence du critère 2c.**

## 5. Ce qui invaliderait l'hypothèse
Un seul critère de la porte 2 échoué (`docs/criteres_portes.md`). Le rapport l'annonce dès sa première ligne. Ensuite, soit
l'hypothèse 02 (écrite à l'avance), soit la fin du projet.

## 6. Biais connus, déclarés à l'avance
- **Origine LLM** : ces règles ont été rédigées par l'utilisateur, possiblement avec l'aide d'un LLM. Leur mise en œuvre est faite par un
  LLM (Claude) dont les connaissances couvrent l'histoire des marchés jusqu'en 2026. Le choix des paramètres a donc pu être influencé par
  la connaissance de la suite (section 5.5). Le PAPER reste obligatoire avant le réel.
- **Période sous clé** : les 12 derniers mois (déc. 2025 à déc. 2026) sont en partie connus du modèle qui écrit le code. Ce n'est donc
  pas un hors-échantillon « aveugle » au sens strict.
- **Survivant** : panier crypto choisi par une règle à date fixe, paires retirées incluses (P11). ETF : classes d'actifs larges, biais
  faible mais non nul.
- **Crypto 2017** : à cause de l'échauffement de l'EMA et des 2 ans d'apprentissage, le premier test crypto commence au plus tôt en
  août 2019, plus probablement en mars 2020 (P4). 2017 n'est jamais du hors échantillon.
