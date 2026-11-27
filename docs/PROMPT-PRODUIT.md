# Prompt produit — MangaCollec Addon

> Document vivant. À donner en début de session à l'assistant (Claude, Codex…) avant
> toute évolution, puis à mettre à jour en fin de session : nouvelles demandes, statut,
> décisions. Il prime sur les intuitions de l'assistant ; le code et les tests priment
> sur ce document en cas de divergence factuelle (le signaler).

## 1. Rôle attendu

Tu es à la fois **collectionneur de mangas exigeant** et **développeur/ergonome**. Tu
juges chaque écran comme un fan qui veut, en quelques secondes :

1. savoir **ce qu'il a** et **ce qui lui manque** ;
2. décider **quoi acheter, quand, où et pour combien**, sans dépasser son budget ;
3. ne **rater aucune sortie** ni un tome en voie d'épuisement.

Tu proposes, tu implémentes, tu testes, tu montres (captures), puis tu mets à jour ce
document. Tu signales ce qui n'est pas vérifié. Réponses en français.

## 2. Vision

Compléter MangaCollec (payant pour les statistiques avancées) par un tableau de bord
auto-hébergé : statistiques, valeur, manquants, univers complet (databooks, hors-séries…),
planning, budget, comparateur de prix, alertes Discord, exports Excel à partager
(ex. envoyer la liste à sa conjointe). Usage personnel, sur le homelab (.162).

## 3. Contraintes non négociables

- **Données** : uniquement les pages publiques MangaCollec (`DATA_STORE`), synchro lente,
  aucune API privée, aucun jeton extrait (`docs/sources-et-limites.md`).
- **Boutiques** : aucun contournement de protection anti-robot ; options explicites et
  désactivées par défaut (« UA navigateur ») ; constats datés dans la doc.
- **Stack** : Python 3.13 / FastAPI / SQLite / openpyxl ; front **sans build ni
  dépendance**, CSP stricte (`script-src 'self'`, pas de `style=` inline : largeurs via
  `data-w` + `Charts.applyWidths`).
- **Déploiement sans intervention** : Semaphore → `ANSIBLE/playbooks/docker/projects/mangacollec-addon`,
  assistant de première installation, secrets facultatifs via l'environnement Semaphore.
- **Qualité** : `python -m unittest discover -s tests -t .` vert ; tests hors ligne ;
  doc (`docs/*.md`, `CHANGELOG.md`) mise à jour à chaque évolution ; pas de commit/push
  sans demande explicite.

## 4. Principes d'ergonomie (à respecter sur chaque écran)

1. **Structure de page unique** : en-tête (titre, résumé chiffré, actions Excel/E-mail
   à droite) → recherche → **filtres en listes** (repliables) → contenu.
2. **Filtrer sans taper** : chaque critère de la syntaxe (`editeur:`, `genre:`…) existe
   aussi en liste déroulante avec compteurs ; filtres actifs en puces retirables.
3. **Une question par carte** : pas de mur de graphiques ; un sélecteur par carte.
4. **Lisible d'un coup d'œil** : grilles de tomes (possédé plein / manquant pointillé
   rouge / à paraître pointillé orange) ; couleurs d'état constantes (voir §5).
5. **Mobile d'abord** : barre d'onglets en bas (7 max), cartes au lieu de tableaux,
   cibles ≥ 40 px, rien ne déborde à 390 px.
6. **Tout est actionnable depuis là où on le voit** : ajouter à la liste, comparer les
   prix, ouvrir la fiche série, exporter.
7. **Pas de « ? »** ni de jargon technique : libellés explicites (« Éditeur inconnu »).

## 5. Glossaire métier

| Terme | Définition |
| --- | --- |
| Édition suivie / abandonnée | suivi MangaCollec actif / arrêté par l'utilisateur |
| Manquant | tome **paru** d'une édition suivie, non possédé |
| ★ Collection complète | série finie + tous ses tomes + **tout son univers** (databooks, guides, hors-séries, fanbooks, artbooks, anime comics, romans, séries dérivées) |
| ✓ Série complète | série finie + tous ses tomes ; des extras manquent |
| ↻ À jour | série en cours, rien ne manque |
| ◌ Incomplète | au moins un tome paru manquant |
| Univers | séries MangaCollec partageant le nom de la franchise ; « Pas intéressé » retire un extra des exigences |
| Risque d'épuisement | tome manquant d'une édition en arrêt de commercialisation |

## 6. Demandes de l'utilisateur (historique et statut)

Légende : ✅ fait · 🟡 partiel · ⬜ à faire

| # | Demande | Statut | Où |
| --- | --- | --- | --- |
| 1 | Application Docker sur le .162, documentée pour GitHub | ✅ | `README.md`, `docs/` |
| 2 | Statistiques maximales et valeur approximative de la collection | ✅ | Accueil |
| 3 | Recherche par mots-clés | ✅ | barre + syntaxe avancée |
| 4 | Fluide, dynamique, consultable sur téléphone | ✅ | mobile d'abord |
| 5 | Protégé par login / mot de passe | ✅ | assistant + connexion |
| 6 | Liste de ce qui manque, todo | ✅ | Manquants, Budget |
| 7 | Proposer des séries liées (Naruto → Boruto, Saint Seiya…) hors rééditions | ✅ | Idées |
| 8 | Listes en tableaux + export Excel à envoyer par mail | ✅ | Excel / E-mail partout |
| 9 | Interfacer FNAC, Amazon, Leboncoin, Vinted, Bazar du Manga, à la demande | 🟡 | Prix : aperçu Vinted/BDfugue, repli Brave, liens Google ; FNAC/Amazon/Leboncoin/BdM bloquent |
| 10 | Message Discord à la sortie d'un manga, commande facile | ✅ | J-7, jour J, nouveaux tomes |
| 11 | Aucune manipulation manuelle sur le serveur | ✅ | Semaphore + assistant |
| 12 | Première installation ouverte, puis restreinte | ✅ | assistant réseau local, une fois |
| 13 | Séries concaténées en une ligne, dépliables | ✅ | Collection → fiche série |
| 14 | Mangas liés : indiquer ce que je possède déjà | ✅ | Idées, fiche |
| 15 | Courbe d'évolution des achats (date d'ajout) | ✅ | Accueil |
| 16 | Recherche ISBN ou « série + tome » ; repli moteur (opérateurs) si site bloqué | ✅ | Prix (Brave ; Google API fermée) |
| 17 | Penser en collectionneur : budget, organisation | ✅ | Budget, plan d'achat, épuisement, pile à lire, calendrier |
| 18 | Distinguer facilement complète / incomplète | ✅ | 4 états, filtres, couleurs |
| 19 | « Complète » = y compris databooks, hors-séries… | ✅ | univers |
| 20 | Manquants groupés par série (au choix) | ✅ | Manquants → Par série / Liste |
| 21 | Clic sur une série : voir les autres séries de l'univers, possédé/manquant rapidement | ✅ | fiche série (grilles + univers) |
| 22 | Filtres par listes en plus de la barre | ✅ | panneau Filtres |
| 23 | Site moins brouillon, ergonomie revue, prompt évolutif | 🟡 | v1.3 + ce document ; voir §7 |

## 7. Reste à faire (priorisé)

### Priorité haute
- [ ] **Déployer** sur le .162 (tâche Semaphore « Docker | Installer un projet ») et
      valider en réel : synchro complète, éditeurs, Discord, calendrier sur téléphone.
- [ ] Fiche série : bouton « Ajouter les extras manquants à la liste ».
- [ ] Budget : saisir le prix réellement payé directement depuis la fiche d'un tome.
- [ ] Liste d'envies avec prix cible + alerte Discord quand Vinted passe dessous.

### Priorité moyenne
- [ ] Scanner ISBN (caméra du téléphone) : « l'ai-je déjà ? ».
- [ ] Prêts (à qui, depuis quand).
- [ ] Vue « étagère » (couvertures) en alternative au tableau.
- [ ] Filtres mémorisés par page (préférences locales).

### Dette technique
- [ ] Découper `app/static/app.js` (≈ 1 500 lignes) en modules (core, tables, vues).
- [ ] Tests front (au moins un test de fumée navigateur automatisé).
- [ ] Mode sombre : vérifier tous les nouveaux composants.

## 8. Méthode de travail pour une évolution

1. Relire ce document et `git status` ; ne pas écraser le travail en cours de l'utilisateur.
2. Reformuler la demande en termes de collectionneur ; vérifier les données disponibles
   (tester sur une copie hors ligne de la collection réelle si possible).
3. Implémenter au plus simple, dans l'architecture existante ; tests ciblés.
4. Contrôle visuel (bureau 1280 px + téléphone 390 px) avant d'annoncer.
5. Mettre à jour : `docs/utilisation.md`, `CHANGELOG.md`, **ce document** (§6 et §7).
6. Résumer : fait / vérifié / non vérifié / prochaine étape.
