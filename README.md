# MangaCollec Addon

**Le gestionnaire de collection manga le plus complet, auto-hébergé et gratuit.**
Tout ce que font les gestionnaires classiques (collection, manquants, planning, notes,
prêts, scan) — plus ce qu'aucun ne propose : **univers complet** (databooks, hors-séries),
**budget et plan d'achat**, **comparateur de prix**, **recommandations « les fans aiment
aussi »**, **liste cadeaux** à partager, alertes Discord, exports Excel.

**Votre collection vous appartient** : l'addon en est la référence. Vous y ajoutez et
retirez vos séries (recherche, AniList, ISBN, saisie manuelle, import CSV/Excel) ;
[MangaCollec](https://www.mangacollec.com) et les autres sites ne sont que des
connecteurs facultatifs, et chaque changement peut être reporté sur vos autres outils
en un clic (⇄). Rien n'est modifié sur les sites.
Comparaison détaillée avec Nautiljon, BDGest', Himiko… : [docs/comparatif.md](docs/comparatif.md).

> Projet personnel, **non affilié** à MangaCollec. Voir [Sources et limites](docs/sources-et-limites.md).

## Fonctionnalités

| Écran | Contenu |
| --- | --- |
| **Accueil** | Valeur neuf / occasion, tomes, éditions, complétion, budget pour compléter, rythme d'achat, record mensuel, courbe de croissance, répartitions par éditeur, genre, type, auteur, statut, année de parution, séries les plus grosses, les plus valorisées, les plus populaires et les plus confidentielles, prochaines sorties |
| **Collection** | Mur de couvertures (état en couleur), ou séries, éditions et tomes en tableau triable, progression, fiche détaillée par édition (grille des tomes, prix unitaire modifiable) |
| **Achats → À compléter** | Tomes parus non possédés des éditions suivies, budget neuf/occasion, sélection multiple → liste d'achats ou relevé de prix |
| **Achats → Sorties** | Planning des tomes à paraître regroupé par mois, envoi du planning sur Discord |
| **Fiche série** | Grilles de tomes par édition, univers (extras et dérivés), note AniList, statut et tomes au Japon (« N à venir en France »), résumé Wikipédia FR, ma note ★ et mon avis, « les fans aiment aussi » |
| **Découvrir** | **Les fans aiment aussi** (recommandations de la communauté AniList, pondérées par vos notes, profil de lecteur) ; séries des mêmes auteurs (*Naruto* → *Boruto*) et du même univers ; rééditions à part |
| **Achats → Prix** | Comparateur de boutiques par ISBN ou « série tome N », avec aperçu des résultats |
| **Achats → Liste & budget** | Budget mensuel, dépenses réelles, prévisionnel 6 mois, **plan d'achat automatique** (sorties du mois, risque d'épuisement, éditions presque complètes), liste d'achats |
| **Réglages** (⚙) | Rubriques en accordéon : sources, synchronisation, alertes Discord, prix moyens, boutiques, sauvegardes |

Transverse :

- **Recherche par mots-clés** sur tous les écrans : `naruto editeur:kana genre:shonen -statut:terminée prix>10 annee:2024`.
- **Export Excel** de chaque tableau tel qu'affiché (filtres et tri compris) et **envoi par e-mail** si un SMTP est configuré.
- **Comparateur de prix** : recherche par ISBN ou « série tome N » sur BDfugue, Vinted,
  Amazon, FNAC, Bazar du Manga, Leboncoin (configurables), avec aperçu dans l'application
  quand le site l'autorise, repli par moteur de recherche (opérateurs `site:`) sinon, et
  filtre regex pour écarter les autres tomes.
- **Alertes Discord** : rappel J-7 (précommande) et jour J pour les tomes des éditions suivies, annonce des nouveaux tomes, récapitulatif budget le 1er du mois.
- **Pile à lire** (lu jusqu'au tome N) et **calendrier des sorties** (.ics) pour l'agenda du téléphone.
- **Mon exemplaire** : prix payé, date, boutique, état, EO / collector / dédicace, emplacement ; **prêts**.
- **Scanner ISBN** avec la caméra : « Vous l'avez déjà ! » en boutique.
- **Liste cadeaux** publique (lecture seule) à envoyer à la famille.
- **Mode local** sans compte MangaCollec, **sauvegardes** (export, restauration, sauvegarde nocturne vers un NAS).
- **Interface mobile** (barre d'onglets, tableaux en cartes), installable comme application (manifeste web).
- **Première installation guidée** puis **connexion par mot de passe** (scrypt, cookie signé,
  limitation des essais), HTTPS par Caddy. Aucun secret à préparer.

## Nouveautés 3.0 — application autonome

Aucun compte externe requis, aucune requête externe sur une installation neuve : connecteurs
activables un par un (Réglages → Connecteurs externes). Corrections manuelles verrouillées,
exemplaires multiples et revente, coffrets, commandes → réception → remboursement, budget
payé/engagé/estimé avec plan d'achat à stratégies, imports prévisualisés, consultation hors
serveur (PWA). Détails : [CHANGELOG](CHANGELOG.md), [modèle de données](docs/DATA-MODEL.md),
[connecteurs](docs/CONNECTORS.md), [plan de test](docs/TEST-PLAN.md), [sécurité](docs/SECURITY.md).

## Démarrage rapide

```sh
cp .env.example .env              # facultatif : SITE_ADDRESS, port…
docker compose up -d --build
```

Ouvrir `https://<SITE_ADDRESS>:10020` depuis le réseau local : l'assistant **Première
installation** crée le compte (mot de passe, pseudo MangaCollec, webhook Discord), puis
disparaît définitivement. La première synchronisation démarre seule.

Le détail (certificat, Discord, e-mail, Ansible/Semaphore, sauvegarde) est dans
[docs/installation.md](docs/installation.md).

## Documentation

- [Installation et exploitation](docs/installation.md)
- [Utilisation](docs/utilisation.md) — écrans, syntaxe de recherche, exports
- [Configuration](docs/configuration.md) — variables d'environnement et réglages
- [Architecture](docs/architecture.md) — modules, modèle de données, synchronisation
- [Sources et limites](docs/sources-et-limites.md) — d'où viennent les données, valorisation, boutiques
- [Journal des versions](CHANGELOG.md)
- [Prompt produit](docs/PROMPT-PRODUIT.md) — vision, règles d'ergonomie, demandes et reste à faire (document vivant)

## Développement

```sh
python -m venv .venv && . .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m unittest discover -s tests -t . -v
# tests navigateur (Chromium headless) :
python -m playwright install chromium
E2E=1 python -m unittest tests.e2e.test_e2e -v
```

Lancement local sans Docker (données dans `./data`, aucun connecteur actif) :

```sh
ADMIN_PASSWORD=motdepasse-local COOKIE_SECURE=false uvicorn app.main:app --port 8000
```

Stack : Python 3.13, FastAPI, SQLite, openpyxl ; interface en JavaScript sans build ni
dépendance externe. Les tests n'utilisent pas le réseau (pages MangaCollec factices).

## Licence

À définir avant publication (aucun fichier `LICENSE` fourni).
