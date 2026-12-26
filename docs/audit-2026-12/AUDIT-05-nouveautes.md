# Audit 2026-12 — 05. Nouvelles fonctionnalités

Règle : une idée n'est retenue que si elle répond à un besoin observé **et n'existe pas déjà**, même en partie.
L'existence a été vérifiée dans le code (recherche citée). Sources : agent 1 (parcours), agent 2 (code),
orchestrateur (vérifications complémentaires du 26/12/2026).

## A. Décidées par l'utilisateur (à spécifier, pas à rediscuter)

| # | Fonctionnalité | Besoin | Existant concerné (vérifié) | Emplacement | Modifications techniques | Complexité | Prio |
|---|---|---|---|---|---|---|---|
| A1 | **Issue GitHub créée directement** depuis « Signaler un problème » | Aujourd'hui : rapport local puis lien `issues/new` prérempli, tronqué à 6 000 caractères, connexion GitHub requise (`parametres.js:697-701`) | `/api/reports*`, dépôt cible `data.repo` | Paramètres › Aide et diagnostic | Appel `POST /repos/{owner}/{repo}/issues` côté serveur ; jeton fine-grained « Issues : écriture » limité au dépôt, stocké en `meta`, jamais renvoyé, ajouté à la liste des secrets ; repli = lien prérempli actuel. Pièce jointe impossible par l'API : le ZIP reste à joindre à la main (à confirmer, AUDIT-04 §9.3) | Moyenne | P1 |
| A2 | **« Télécharger le diagnostic (.zip) »** purement technique | Analyser un problème ensemble sans donnée personnelle ni clé | `server_context` (`reports.py:64`), `clientContext()` (`core/diagnostics.js`), Avancé › Système et Journal | Paramètres › Aide et diagnostic | **Liste blanche** : version, schéma, nombre de lignes par table, santé des connecteurs (sans URL ni message brut), 10 dernières tâches (statut, durée, code d'erreur, sans champ libre), erreurs JS récentes, navigateur ; tampon mémoire des derniers journaux applicatifs **expurgés** (secrets connus, paramètres d'URL `key`/`token`, e-mails, pseudo MangaCollec, IP, titres). Aperçu du contenu avant téléchargement. Il n'y a aucun fichier de journal aujourd'hui (`main.py:24`, sortie standard seulement) | Moyenne | P1 |
| A3 | **Rubrique unique des clés API** (Brave, Google Books, jeton GitHub) | Brave caché sous Avancé, Google Books non saisissable (`main.py:330-334`) | `PUT /api/account/integrations`, verrous `*_locked`, `runtime.py` | Paramètres › Connecteurs et clés API | Table déclarative unique des secrets (lue par `runtime`, `backup.SECRET_META`, `/api/status`) **avant** d'ouvrir la saisie | Faible à moyenne | P1 |
| A4 | **Retrait du favori « Envoyer à MangaTrack »** | Jugé inutile | `capture.py`, `pages/capture.js`, `/api/capture/bookmarklet`, `share_target` du manifeste | — | Retrait du code et des tests ; **conserver** les prix déjà capturés (`prices.source='capture'`) | Faible | P2 |

## B. Propositions nouvelles

| # | Fonctionnalité | Besoin | Valeur | Vérification « n'existe pas » | Emplacement | Modifications | Dépendances | Risques / maintenance | Complexité | Prio |
|---|---|---|---|---|---|---|---|---|---|---|
| B1 | **« Comparer les prix »** à la demande (FNAC, AbeBooks, Vinted après lecture des CGU) | Voir plusieurs offres d'un tome, neuf et occasion, frais de port compris | Forte | Le relevé actuel ne couvre que les boutiques configurées avec un seul prix par boutique ; détail AUDIT-06 | Panneau tome (liste « Prix et où l'acheter » unifiée, R12) | Parseurs par source sur `pricing`, colonnes facultatives dans `prices` (migration v16) — **pas** de second système de prix | Lot 2 (robots.txt, bascule des routes legacy, SSRF) | CGU, blocages, pages qui changent : tests sur pages enregistrées | Moyenne | P2 |
| B2 | **Alerte « prix cible atteint »** | Un prix cible se saisit déjà (`PUT /api/todos/{id}/target`) mais ne sert qu'au plan d'achat (`purchases.py:510`) | Forte, réutilise une donnée existante | aucune occurrence de `target_price` dans `notify.py` ni dans le planificateur | Notifications + étiquette dans Ma liste | Contrôle après chaque relevé lancé par l'utilisateur (pas de collecte quotidienne) | B1 | Faible | Faible à moyenne | P3 |
| B3 | **Mode inventaire** dans le mode magasin (scans en rafale qui marquent possédé, compteur, annulation) | Rattraper une étagère tome par tome demande scan → verdict → action → rescan | Forte au démarrage | un scan = un verdict (`magasin.js:349-360`) | Mode magasin, interrupteur « Inventaire » | Réutilise `scan()` et `PUT /api/volumes/{id}/owned` | — | Faible | Moyenne | P3 |
| B4 | **Annuler** après « Marquer possédé » / « Retirer de la collection » (toast avec action) | Erreur de toucher fréquente sur mobile | Moyenne | seul toast avec « Annuler » : `accueil-widgets.js:285` | Panneau tome, grille série | Composant toast existant | — | Faible | Faible | P3 |
| B5 | **Pastille sur la roue ⚙ (mobile)** quand des écarts sont à arbitrer ou une mise à jour est disponible | Sur téléphone, rien ne signale les écarts | Moyenne ; compense R2 | pastille limitée à `isDesktop()` (`nav.js:455-465`) | En-tête | — | R2 | Faible | Faible | P3 |
| B6 | **Rééditions** : signaler qu'une nouvelle édition d'une série possédée paraît (perfect, deluxe, coffret) | Le collectionneur apprend tard les rééditions | Moyenne | aucune occurrence de « réédition » dans `app/` ; les nouvelles éditions arrivent par la synchronisation mais ne sont pas signalées | Accueil (widget Nouveautés) + Discord | Comparer les éditions d'une série avant/après synchronisation | Synchronisation MangaCollec active | Faux positifs (éditions étrangères) | Moyenne | P4 |
| B7 | **Jeton d'API personnel** pour automatisations (Home Assistant, scripts) en lecture seule | Aujourd'hui l'API n'accepte que la session du navigateur | Faible à moyenne (profil « geek ») | aucune authentification par en-tête (`Bearer`, `X-Api-Key`) dans `app/` | Paramètres › Connecteurs et clés API | Jeton haché en `meta`, portée lecture seule, révocable | A3 | Surface d'attaque supplémentaire | Moyenne | P4 |

## C. Écartées (existent déjà ou inflation)

- Liste de souhaits partageable : existe (Liste cadeaux, `/api/gift`).
- Calendrier des sorties et abonnement agenda : existent (Achats › Calendrier, `.ics`).
- Objectif de lecture annuel : existe (Stats › Lecture).
- Budget par série, annuel, exceptionnel : existent (Achats › Budget).
- Recommandations : existent (Collection › Idées).
- Doublons physiques et exemplaires : existent (`copies`, onglet Doublons).
- Prêts : existent (`loans`).
- Séries en arrêt de commercialisation / épuisées : déjà priorisées par le plan d'achat (« Risque d'épuisement »).
- Optimisation du panier et frais de port : panier du jour en mode magasin (`magasin.js:4`) et port par commande dans le plan (`purchases.py:574`) ; l'optimisation multi-boutiques dépend de B1 et n'a de sens qu'après lui.
- Nouveau tableau de bord « valeur » ou nouveau menu de diagnostic : augmenterait les doublons (R9–R11) ; intégré aux écrans existants.
