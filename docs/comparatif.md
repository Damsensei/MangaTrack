# Comparatif des gestionnaires de collection manga

Analyse menée le 28/11/2026 pour positionner MangaCollec Addon. Sources publiques
(pages des éditeurs, fiches App Store, articles) ; certaines fonctionnalités de
BDGest' Online et Himiko n'ont pas pu être confirmées et sont signalées comme telles.

## Outils étudiés

| Outil | Modèle | Points forts constatés |
| --- | --- | --- |
| **MangaCollec** | site + appli, statistiques avancées payantes | catalogue FR très complet, planning perso, « Compléter », envies |
| **Nautiljon** | site communautaire | collection et **liste d'achats distinctes** (vert / jaune), planning mensuel signalant nouveautés, rééditions et **derniers tomes**, planning perso, notes et commentaires ([actualité Nautiljon](https://www.nautiljon.com/actualite/actualite-du-site/nouveaute-gerez-maintenant-votre-collection-facilement-directement-depuis-les-fiches-mangas,10558.html), [planning](https://www.nautiljon.com/forum/nautiljon.com/le+site+-+forum/nouveaut%C3%A9+mangas+-+planning+et+collections+!-44247,0.html)) |
| **BDGest' Online** | logiciel en ligne sous licence (Bédéthèque) | gestion de collection BD/manga liée à la base Bédéthèque ; cote, EO, prêts, emplacement **non confirmés** par nos sources ([BD Gest'](https://everybodywiki.com/BD_Gest%27)) |
| **Himiko** | appli mobile (2026) | ajout par **scan** ou recherche, tomes **lus**, **notes perso**, **partage** de la bibliothèque, calendrier, fil social, quiz ([himikoapp.com](https://himikoapp.com/), [fiche](https://mwm.ai/apps/himiko-collection-manga/6757397120)) |
| Manga-news | site | états de série : incomplète, complète, **en pause, stoppée, prêtée, en vente** ([FAQ](https://www.manga-news.com/index.php/faq)) |
| Manga Vault, MyMangaLibrary | applis | scan code-barres, **alerte doublons**, éditions, manquants, envies, calendrier ([Manga Vault](https://mangavault.app/)) |
| MangaCollector (libre) | PWA auto-hébergée | **hors ligne**, scan, métadonnées MyAnimeList / MangaDex ([GitHub](https://github.com/Dim145/MangaCollector)) |

## Matrice : ce qui existe ailleurs et notre réponse

| Fonctionnalité | Vu chez | MangaCollec Addon |
| --- | --- | --- |
| Collection, éditions, tomes | tous | ✅ (+ fiche série avec grilles) |
| Liste d'achats distincte | Nautiljon, MangaCollec | ✅ Budget → liste d'achats, plan d'achat automatique |
| Planning perso, derniers tomes | Nautiljon, MangaCollec | ✅ Sorties, Discord J-7/J, calendrier .ics |
| Statistiques avancées | MangaCollec (payant) | ✅ gratuites et plus poussées (valeur, budget, évolution) |
| Note et avis perso | Nautiljon, Himiko | ✅ note /10 + avis par série |
| Tomes lus | Himiko | ✅ pile à lire (lu jusqu'au tome N) |
| Exemplaire : prix payé, date, lieu, état, EO/collector/dédicace, emplacement | BDGest (attendu) | ✅ « Mon exemplaire » |
| Prêts | Manga-news, BDGest (attendu) | ✅ prêter / rendu, liste des prêts |
| Scan code-barres | Himiko, Manga Vault, BDovore | ✅ scanner caméra (Chrome/Edge Android) + saisie ISBN |
| Alerte doublon | Manga Vault | ✅ le scan dit « Vous l'avez déjà ! » |
| Partage | Himiko | ✅ **liste cadeaux** publique en lecture seule |
| Métadonnées externes | MangaCollector | ✅ AniList (note, statut Japon, tags) + **Wikipédia FR** |
| Recommandations « les fans aiment aussi » | — (rare) | ✅ **communauté AniList** pondérée par vos notes |
| Univers complet (databooks, hors-séries) | — | ✅ exclusif : ★ collection complète |
| Comparateur de prix multi-boutiques | — | ✅ aperçu + repli moteur + historique des prix |
| Budget mensuel et plan d'achat | — | ✅ exclusif |
| Hors ligne / sans compte | MangaCollector | 🟡 mode local (sans profil MangaCollec) ; appli mobile hors ligne : à venir |
| Sauvegarde où l'on veut | — | ✅ export/restauration + sauvegarde nocturne (NAS, dossier synchronisé) |
| Social, quiz, collaboratif | Himiko | ✗ hors périmètre (choix) |

## Positionnement

**Le compagnon le plus complet pour collectionneur exigeant, auto-hébergé et gratuit** :
tout ce que proposent les gestionnaires classiques, plus ce qu'aucun ne fait — univers
complet, budget et plan d'achat, comparateur de prix, recommandations de la communauté,
liste cadeaux — sans dépendre d'un compte payant.
