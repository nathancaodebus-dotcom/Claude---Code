# Porte 1 : données. Verdict : NON FRANCHIE, 5 critères sur 6 satisfaits

**Le critère 4 (contrôle de SPY contre une seconde source indépendante) n'est pas satisfait :** aucune seconde source n'est joignable depuis l'environnement d'exécution. Les 5 autres critères sont satisfaits. Une décision de ta part est nécessaire (§ 6).

Date : 2026-12-15. Empreinte de la configuration : `07f64fdefa07e18e…` (`python -m config.loader`).
Empreintes de contenu par actif : `data/manifest/processed.json`. Bruts : `data/manifest/binance_archive.jsonl`, `data/manifest/yahoo.jsonl`.
Légende : **[V]** vérifié par un test ou un calcul exécuté ; **[S]** supposé, non vérifié.

## 1. Critères de la porte 1 (`docs/criteres_portes.md`)

| # | Critère | Statut | Preuve |
|---|---|---|---|
| 1 | BTC 4h depuis la première bougie, SPY 1d, panier gelé avec dates de cotation lues dans les données | ✅ [V] | § 2, `config/assets.yaml` |
| 2 | Bruts immuables, avec source, date et SHA-256 dans un manifeste versionné | ✅ [V] | fichiers en lecture seule, réécriture refusée (test), `pipeline verifier` : « bruts intacts » |
| 3 | Contrôles automatiques passés ou anomalies résolues | ✅ [V] | 247 anomalies détectées, 247 résolues avec justification, 0 actif bloqué (§ 3) |
| 4 | SPY contrôlé contre une **seconde source** (écart annuel < 0,5 pt) | ❌ | Stooq et FRED refusent la connexion depuis le cloud. Seul un contrôle interne a été fait (§ 4) |
| 5 | Reproductibilité | ✅ [V] | 1 204 archives Binance retéléchargées : identiques octet pour octet. 13 séries Yahoo : identiques entre deux instantanés. Reconstruction des données transformées : empreintes identiques (§ 5) |
| 6 | Tests verts, dont l'anti-données futures | ✅ [V] | 44 tests verts ; ruff et mypy strict sans erreur |

## 2. Couverture

| Actif | Rôle | Première bougie | Dernière | Hors échantillon estimé* |
|---|---|---|---|---|
| BTC/USDT 4h | tradé | 2017-08-17 | 2026-12-14 20:00 | 2020-03 → 2025-12 (5,8 ans) |
| SPY 1d | tradé | 1993-01-29 | 2026-12-14 | 1998-11 → 2025-12 (27,1 ans) |
| ETH, BNB, TRX, XRP, BCH, LTC, VET, LINK | panier | 2017-08 à 2019-11 | 2026-12-14 | 3,5 à 5,8 ans chacun |
| MATIC/USDT | panier | 2019-04-26 | **2024-09-10 (retirée)** | 2,8 ans |
| EOS/USDT | panier | 2018-05-28 | **2025-05-26 (retirée)** | 4,4 ans |
| QQQ, IWM, EFA, EEM, TLT, IEF, GLD, DBC, VNQ, XLE | panier | 1998-12 à 2006-02 | 2026-12-14 | 14 à 21 ans chacun |
| ^IRX (taux sans risque), CHF=X (USD/CHF) | références | 1970 / 2003-09 | 2026-12-14 | - |

\* Après l'échauffement de l'EMA et la première fenêtre d'apprentissage, hors période sous clé (12 derniers mois). Total : **≈ 53 années-actif crypto et ≈ 205 années-actif ETF** [V, calcul]. Le critère 2a (≥ 100 trades) paraît atteignable [S, la fréquence réelle sera mesurée en phase 2]. Le critère 2c porte sur la période commune BTC + SPY : mars 2020 à décembre 2025.

**Panier crypto** (règle P11 appliquée mécaniquement, classement complet dans `docs/univers/panier_crypto_classement.csv`) : ETH, MATIC, BNB, TRX, XRP, EOS, BCH, LTC, VET, LINK.
Deux des dix paires ont été retirées de la cote depuis : la règle à date fixe limite bien le biais du survivant [V].
Limite [V] : avant le 2019-11-28, Binance cotait Bitcoin Cash sous un autre symbole (BCHABC). La règle prend le symbole présent dans la fenêtre de référence, donc l'historique de BCH commence à cette date.

## 3. Qualité : ce qui a été trouvé et décidé

Toutes les résolutions sont dans `data/anomalies_resolues.yaml`, chacune justifiée. Aucune donnée brute n'a été modifiée, aucune bougie n'a été exclue.
- **Trous** : 9 arrêts de toute la plateforme Binance (2017-2020), avec les mêmes bougies manquantes sur toutes les paires. [V] Pas de saut de prix de part et d'autre d'un trou (|log| < 0,02). Les trous ne sont pas remplis : ces bougies n'ont pas existé.
- **ETF** : aucun trou ni aucune séance hors du calendrier NYSE sur 33 ans [V]. 14 séances extrêmes, toutes pendant les krachs de 2001, 2008 et 2020, acceptées.
- **Crypto** : les mouvements extrêmes tombent sur des krachs qui touchent tout le marché (12/03/2020, 19/05/2021, 10/10/2025) ou sur des événements propres à un actif, avec des volumes de 2 à 60 fois la médiane et des niveaux conservés ensuite [V].
- **Contrôle ajouté en cours de phase** : les mèches aberrantes. Il a été ajouté après avoir découvert un **plus bas à 0,0001 USDT sur LINK le 12/03/2020 à 08h** (prix d'environ 3 USDT, log −10). Les autres contrôles ne portaient que sur les clôtures et les ouvertures. Le seuil (0,40 en 4h, 0,20 en 1d) a été fixé à ce moment-là et est noté comme tel dans `config/data.yaml`. Ce contrôle ne modifie aucune règle de trading.
- **Séries de référence** : quelques jours fériés sans valeur (Columbus Day et Veterans Day pour ^IRX). En phase 2, la dernière valeur connue sera reportée.

## 4. SPY : ce qui a été vérifié, et ce qui ne l'a pas été

- [V] Contrôle **interne** à Yahoo : le rendement total recalculé à partir des prix et des dividendes bruts (136 dividendes, aucun split) s'écarte de la série `adjclose` de **0,04 point au plus par an** (2020). Les dividendes et les prix sont donc lus correctement.
- [V] La retenue de 15 % sur les dividendes coûte en moyenne 0,30 point par an.
- ❌ Ce contrôle ne protège pas contre une erreur de Yahoo lui-même. Le critère 4 exige une source indépendante.

## 5. Reproductibilité
- [V] Second téléchargement des 1 204 archives Binance utilisées : toutes identiques au manifeste. Chaque archive est aussi vérifiée contre l'empreinte officielle publiée par Binance.
- [V] Deux instantanés Yahoo (12:18 et 12:37 UTC) : identiques sur toutes les séances clôturées, pour les 13 séries.
  **Limite** : un intervalle de 20 minutes ne dit rien des révisions de Yahoo dans le temps. Chaque futur téléchargement sera comparé au précédent.
- [V] Reconstruire les données transformées depuis les bruts donne les mêmes empreintes.

## 6. Décisions demandées
- **D1 : seconde source pour SPY (critère 4).** Options :
  a. **Tiingo** (gratuit, clé personnelle) : tu autorises `api.tiingo.com` et tu saisis la clé dans le formulaire sécurisé de l'environnement. Je fais le contrôle ici. *Recommandé.*
  b. Tu lances un petit script sur ta machine (Stooq, sans clé) et tu déposes le CSV dans le dépôt. Je l'enregistre comme brut immuable et je fais la comparaison.
  c. Tu acceptes de remplacer le critère 4 par le contrôle interne du § 4. C'est un affaiblissement d'un critère écrit à l'avance : je le déconseille.
- **D2 : exécution d'un stop sur une mèche aberrante** (cas LINK du 12/03/2020). Proposition : appliquer la règle générale de la section 4.2 sans exception. Stop touché → exécution au prix du stop moins le slippage, ou à l'ouverture en cas de gap. Le cas est publié à part dans le rapport de phase 2. Il concerne le panier d'observation, pas un actif tradé.
- **D3 : confirmer le gel du panier** (liste ci-dessus, `gele_le: 2026-12-15`).

## 7. Ce qui reste supposé [S]
Le contexte de marché cité dans les justifications (krachs, annonces) vient de connaissances générales et n'a pas été vérifié sur une source externe. Les décisions s'appuient sur ce qui est constaté dans les données (volumes, simultanéité entre actifs, niveaux conservés).

## 8. Décisions du propriétaire (2026-12-15)
Réponse écrite : « je valide tes propositions, option Tiingo pour SPY ».
- **D1** : seconde source = Tiingo. Le code est prêt (`data_engine/sources/tiingo.py`, `data_engine/cross_check.py`, commande `python -m data_engine.pipeline controle-croise`, tests hors ligne verts). **En attente de la clé API**, promise pour le soir même. Critère écrit à l'avance et inchangé : écart de rendement total annuel < 0,5 point chaque année (dividendes bruts des deux côtés).
- **D2** : validée. Règle générale de la section 4.2 sans exception pour les mèches aberrantes. Le cas LINK du 12/03/2020 sera publié à part dans le rapport de phase 2.
- **D3** : validée. Panier gelé au 2026-12-15 (`config/assets.yaml`).

Statut : **porte 1 en attente du seul critère 4.**
