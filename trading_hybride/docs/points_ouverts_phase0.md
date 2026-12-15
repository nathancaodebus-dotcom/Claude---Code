# Points ouverts de la phase 0 : contradictions, risques, points irréalisables

Rédigé le 2026-12-15, avant tout code de données ou de stratégie.
Légende : **[V]** vérifié par un calcul ou un test exécuté ; **[S]** supposition ou jugement d'expert, non vérifié.
Chaque point se termine par une **proposition**. Rien n'est appliqué au-delà de ce qui est écrit dans `config/` sans ta validation.

---

## A. Contradictions ou ambiguïtés qui changent un résultat

**P1. « Limite de perte journalière » non définie (7.4).** [V]
Le contrôle 7.4 la cite, mais elle n'existe pas dans 7.1. La seule limite journalière est le niveau 1 (2,5 % sur 24 h).
→ *Proposition* : limite journalière = niveau 1. Le contrôle passe (2 × 1 % = 2 % ≤ 2,5 %). C'est ce que fait déjà `config/schema.py`.

**P2. Niveau 4 et drawdowns n'ont pas la même base (7.4).** [V]
2a et 2b se mesurent depuis le plus haut ; le niveau 4 se mesure sur le capital versé. « Un seuil plus serré que le précédent » compare donc des grandeurs différentes.
→ *Proposition* : vérifier l'ordre 8 % < 12 % < 20 % comme garde-fou (déjà codé), et mesurer chaque niveau sur sa propre base.

**P3. Définition du R incohérente avec le cas de test 7.2.** [V]
Cas 7.2 : risque 50, stop à 2 000 sous l'entrée, coût unitaire 180, quantité 0,02293. Le coût du trade vaut 4,13 USD.
- Rapporté au budget de risque (50), cela fait **0,083 R**.
- Rapporté au risque prix `quantité × (entrée − stop)` = 45,86, cela fait **0,090 R**, le chiffre du cahier des charges.
→ *Proposition* : `R = quantité × (entrée − stop initial)`, coûts exclus. C'est le choix le plus prudent pour le filtre `cout_max_par_trade`, et il est cohérent avec le chiffre 0,09. Conséquence : une perte au stop vaut environ −1,09 R une fois les coûts inclus, et non −1 R.

**P4. Premier test crypto « vers août 2019 » : incompatible avec l'EMA 1200.** [V]
BTC/USDT existe sur Binance depuis le 17 août 2017. L'EMA 1200 en 4h demande 200 jours d'échauffement (jusqu'à début mars 2018). Avec 24 mois d'apprentissage complets *après* l'échauffement, le premier test commence vers **mars 2020**. Si l'on garde août 2019, la première fenêtre d'apprentissage ne compte qu'environ 17 mois exploitables.
→ *Proposition* : premier test le 1er mars 2020 pour BTC. Les cryptos du panier ne sont testées qu'après leur propre échauffement + 24 mois. Cela retire environ 7 mois de hors échantillon BTC. Les deux options sont défendables ; il faut juste trancher **avant** les tests.

**P5. Le walk-forward n'a presque rien à « apprendre ».** [S]
Les règles n'ont aucun paramètre ajusté en continu : l'apprentissage ne fait que choisir 1 combinaison sur 9. Le critère 2f évalue de toute façon les 9.
→ *Proposition* (déjà écrite dans `criteres_portes.md`) : sélection par profil et par fenêtre, selon l'espérance nette en R sur l'apprentissage, tous actifs du profil réunis, avec une règle d'égalité fixée. On choisit la clôture forcée à la frontière plutôt que la purge : la purge demande la « durée maximale observée », qui se lit sur les données de test elles-mêmes.

**P6. Le Sharpe dégonflé (2g) dépend de choix non écrits.** [S]
Il faut fixer : la série (rendements journaliers du portefeuille), le nombre d'essais, et la variance des Sharpe entre essais. L'essai antérieur (rotation par momentum) doit-il compter ? Ses Sharpe ne sont pas connus.
→ *Proposition* : essais = 18 combinaisons + 1 essai antérieur = 19 au départ. Variance calculée sur les 18 essais H01. Avec seulement ~5 à 6 ans de hors échantillon et une exposition faible, **2g est très exigeant [S]** : il faudra probablement un Sharpe HE supérieur à 0,8-1,0.

**P7. Critères 2c et 2d : ce qu'ils signifient vraiment.** [S]
Avec 0,5 % de risque par trade et un stop à 3 × ATR (environ 4 à 8 % du prix en 4h, 3 à 5 % sur SPY), une position pèse environ 7 à 15 % du capital. L'exposition moyenne du portefeuille sera donc d'environ 5 à 20 %.
- **2d** (perte maximale plus faible que la référence) sera presque automatiquement vrai : peu informatif.
- **2c** (Sharpe ≥ 50/50 BTC/SPY) sera très difficile : de 2020 à 2025, le 50/50 a eu un Sharpe historiquement élevé [S, à mesurer].
→ *Proposition* : garder les critères tels quels (on ne les affaiblit pas). En plus, publier la comparaison avec la référence n°2 (achat-conservation ramené à la même volatilité), qui mesure le vrai « à risque égal » de la question Q1. Elle reste informative et n'entre pas dans le verdict, sauf si tu décides de l'ajouter **maintenant**.

**P8. Dividendes SPY et fiscalité suisse.** [S]
Les cours « ajustés » de Yahoo réinvestissent les dividendes **bruts**. Un résident suisse subit une retenue US de 15 % (avec W-8BEN), en partie récupérable via l'impôt suisse. Les cours ajustés surestiment donc un peu la référence et la stratégie.
→ *Proposition* : recalculer le rendement total à partir des prix bruts et des dividendes, nets de 15 % de retenue, pour la stratégie comme pour la référence. Le chiffre de 15 % reste à vérifier (8.1).

**P9. Séries manquantes au cahier des charges.** [V]
Résultats en CHF (1.5) et cash rémunéré (référence n°2) demandent deux séries : USD/CHF quotidien et taux sans risque (T-bill US 3 mois).
→ *Proposition* : FRED (DTB3, DEXSZUS), avec contrôle croisé Yahoo (^IRX, CHF=X). Le taux sans risque pour le CHF (SARON) est publié pour information seulement.

**P10. Le mot SELL et les API de brokers.** [V]
CCXT et les brokers attendent `side="sell"` pour clôturer une position. Interdire le mot partout est impossible au niveau de l'API.
→ *Proposition* : le mot n'apparaît qu'une fois, sous forme de constante construite dans l'adaptateur de broker (traduction CLOSE → côté broker), avec une exception documentée dans le test de conventions. Le reste du code n'utilise que OPEN_LONG / HOLD / CLOSE / NO_TRADE.

**P11. Panier d'observation et biais du survivant.** [S]
Choisir aujourd'hui « 10 cryptos liquides » revient à choisir celles qui ont survécu. Une règle à date fixe évite ce biais : les 10 paires */USDT les plus échangées sur Binance au 1er janvier 2020, hors BTC, stablecoins et jetons à levier, y compris celles retirées depuis (archives data.binance.vision).
Avec 2020-01-01, le premier test d'un actif du panier tombe vers fin 2022 (échauffement + 24 mois). SOL (cotée en août 2020) n'y serait pas.
→ *Proposition* : garder la règle à date fixe (2020-01-01). La liste est produite par le code en phase 1, puis tu la gèles. Pour les ETF, la liste proposée dans `config/assets.yaml` couvre des classes d'actifs larges, cotées avant 2008 [S, dates à lire dans les données].

## B. Risques et points peu réalistes

**P12. Le nombre de trades pour la porte 2 est atteignable, mais avec beaucoup de corrélation.** [S]
Ordre de grandeur hors échantillon (à mesurer en phase 2) : BTC ~ 5 à 6 ans × 6 à 13 trades par an ; SPY ~ 25 ans × 2 à 3 ; panier ETF ~ 10 × 15 à 20 ans × 2 à 3 ; panier crypto ~ 10 × 2 à 4 ans × 6 à 13. Total probable : plusieurs centaines, donc 2a devrait passer. En revanche, le bootstrap par blocs élargira beaucoup les intervalles (les cryptos cassent leurs plus hauts en même temps).

**P13. Porte 5 : coût et durée.** [S]
200 signaux PROPRES clôturés demandent probablement **12 à 24 mois** de temps réel, pas 6. Le Critique est appelé aussi sur les signaux du panier, ce qui coûte de l'API.
Le critère d'abandon « coût > 2 % du capital » rend Opus coûteux pour un petit capital. Par exemple, avec 10 000 CHF, le plafond est de 200 CHF par an, tous coûts compris (API, données, serveur).
→ *Proposition* : fixer `capital_prevu_chf` maintenant, et mesurer le coût par appel en phase 4 avant de choisir le modèle.

**P14. Calibration des coupe-circuits (7.5) : chiffres reproduits, mais pour un autre type de stratégie.** [V]
Simulation indépendante (`docs/verifications/calibration_coupe_circuits_7_5.py`, 100 000 tirages) :
système conforme 2a = 25,9 %, 2b = 1,0 %, niveau 3 = 1,9 % (cahier des charges : 26 / 1 / 2) ; système sans avantage 2b = 48 %, niveau 3 = 61 %, l'un des deux = 63 % (cahier : 52 / 64 / 66). Les petits écarts viennent de la prise en compte ou non du niveau 2a.
**Mais** ces chiffres supposent des gains fixes de 1,8 R. La stratégie V1 n'a pas d'objectif : beaucoup de pertes d'environ −1,09 R, et quelques gains de +5 à +15 R. Avec une distribution aussi asymétrique, le test du niveau 3 (moyenne − 2,5 σ/√n) est mal calibré [S].
→ *Proposition* : en phase 3, recalibrer par rééchantillonnage des vrais trades hors échantillon (déjà prévu), avec un seuil de niveau 3 obtenu par bootstrap plutôt que par la loi normale. Les niveaux 2b et 4 ne sont jamais relevés.

**P15. Niveau 1 presque inerte.** [S]
Avec 1 % de risque ouvert au maximum, perdre 2,5 % en 24 h suppose des gaps de plus du double des stops. C'est cohérent (c'est la marge voulue par 7.4), mais il ne se déclenchera qu'en cas de vrai krach ou de bug. C'est aussi un bon détecteur de bug.

**P16. Règle de coût et stop minimal : la vraie contrainte est le coût.** [V]
Avec 0,30 % aller-retour et un coût maximal de 0,10 R, le stop doit être à au moins **3 % du prix** (0,30 / 0,10). C'est bien plus contraignant que le minimum de 1 %. En période calme, 2,5 × ATR(84) en 4h peut tomber sous 3 % : ces signaux seront rejetés.
→ La règle s'applique **à l'identique** en backtest (signal compté comme rejeté et suivi). Le taux de rejet sera publié.

**P17. Risque ouvert d'une position en gain : définition à fixer.** [S]
Quand le stop suiveur passe au-dessus du prix d'entrée, le « risque ouvert » peut se compter depuis l'entrée (0, voire négatif) ou depuis le prix courant (perte de gains latents).
→ *Proposition* : `risque_ouvert = Σ quantité × max(0, prix_entrée − stop) + coûts de sortie`. C'est la mesure du risque de perte de capital, standard en suivi de tendance. Un second trade reste ainsi possible pendant une longue tendance. L'alternative (depuis le prix courant) est plus prudente mais bloquerait la deuxième position la plupart du temps.

**P18. Le moteur de risque intervient dès la phase 2.** [V]
La porte 2c/2d porte sur un portefeuille dimensionné selon 7.2, avec les niveaux 2a et 2b. La taille de position et les limites (module `risk/`) doivent donc exister dès la phase 2, avant le PaperBroker.
→ *Proposition* : en phase 2, `risk/sizing.py` et `risk/limits.py`, purs et testés (cas 7.2 + tests de propriétés) ; coupe-circuits 2a/2b simulés dans le backtest. Le reste (niveau 1 en temps réel, niveau 3, réconciliation) en phase 3.

**P19. Période sous clé et connaissances du modèle qui code.** [V]
Période sous clé : déc. 2025 à déc. 2026. Le modèle qui écrit ce code a des connaissances qui vont jusqu'en 2026 environ. Le contrôle de cohérence final n'est donc pas « aveugle » vis-à-vis de l'auteur. C'est sans conséquence tant que les règles et les critères sont figés maintenant (c'est le cas), mais le rapport de phase 2 le mentionnera.

**P20. Dates des modèles Claude (5.5).** [V]
Je ne peux pas vérifier aujourd'hui, sur une source officielle, la fin d'entraînement ni la date de sortie de claude-opus-5-5 : elles sont notées `null` (INCONNU, donc traité comme CONTAMINÉ). Elles seront renseignées en phase 4, avec la source.

**P21. Accès réseau de l'environnement de développement.** [V]
Depuis ce conteneur cloud, les hôtes api.binance.com, data.binance.vision, query1.finance.yahoo.com, fred.stlouisfed.org et stooq.com sont **refusés** par le proxy. La phase 1 demandera soit de les autoriser dans l'environnement, soit d'exécuter le téléchargement sur ta machine. Par ailleurs, Binance bloque certaines régions (erreur HTTP 451 depuis des IP américaines) [S] : data.binance.vision (archives publiques) est la source la plus sûre pour l'historique.

**P22. Seconde source pour les ETF.** [S]
Le contrôle croisé de SPY avant la porte 2 demande une seconde source gratuite (Stooq ou Tiingo, ce dernier avec une clé gratuite). Leurs ajustements de dividendes diffèrent : la comparaison se fait sur le rendement total recalculé (P8), pas sur les cours ajustés.

**P23. Intraday actions, news et LLM.** [V]
Hors périmètre V1, conformément au cahier des charges. L'archivage des news commence en phase 3 au plus tôt. On ne reconstitue pas le passé.

## C. Décisions attendues de ta part (porte 0)
1. P3 : définition du R. 2. P4 : premier test crypto (mars 2020 ou août 2019). 3. P6 : l'essai antérieur compte-t-il dans le Sharpe dégonflé ?
4. P7 : ajouter la référence à volatilité égale comme critère, ou la garder en information. 5. P10 : exception SELL dans l'adaptateur.
6. P11 : règle du panier crypto (date 2020-01-01) et liste ETF. 7. P17 : définition du risque ouvert. 8. P13 : capital prévu.
9. P21 : où exécuter le téléchargement des données. 10. Validation de `docs/hypothese_01.md` et `docs/criteres_portes.md`.
