# MangaTrack

**Votre collection de mangas, chez vous.** Ce que vous possédez, ce qu'il vous reste à lire,
ce qui vous manque, ce qui sort et ce que vous pouvez encore dépenser ce mois-ci, sur une seule
application auto-hébergée, gratuite et sans publicité.

![Accueil de MangaTrack sur ordinateur](docs/images/accueil-ordinateur.png)

> Projet personnel, **non affilié** à MangaCollec ni à aucun autre site cité.
> Captures réalisées avec des données fictives.

---

## En bref

- 📚 **Votre collection vous appartient** : MangaTrack est la référence. Les sites comme
  [MangaCollec](https://www.mangacollec.com) sont des sources facultatives, jamais obligatoires.
- 🔎 **Recherche naturelle** : tapez « Boruto tome 4 », un ISBN ou `editeur:kana lu:non`.
- 💶 **Budget réel** : ce que vous avez payé, ce qui est engagé, ce qu'il reste ce mois-ci et
  quoi acheter en priorité.
- 🏪 **Mode magasin** : scannez un code-barres en librairie, MangaTrack vous dit si vous l'avez déjà.
- 🔄 **Écarts entre sources** : MangaTrack compare votre collection à MangaCollec et vous guide pour la mettre à jour.
- 📱 **Ordinateur et téléphone** : barre latérale complète et pleine largeur sur grand écran,
  application installable sur le téléphone.
- 🔒 **Rien ne sort sans votre accord** : une installation neuve ne contacte aucun site ;
  chaque connecteur s'active un par un.

## Ce que vous pouvez faire

| Je veux… | Où |
| --- | --- |
| Voir l'essentiel d'un coup d'œil | **Accueil** : chiffres clés, puis À lire, Budget et achats, Compléter ma collection, Suivi |
| Parcourir mes séries | **Collection** : mur de couvertures ou liste, fiche détaillée par série, détail d'un tome affiché sous sa grille |
| Savoir quoi lire ensuite | **Collection › Lecture** et « Continuer ma lecture » sur l'accueil |
| Gérer mes achats | **Achats** : liste d'achats, envies, budget du mois, plan d'achat, calendrier des sorties (.ics) |
| Ne pas racheter un tome en boutique | **Mode magasin** : scan ou « titre tome N » |
| Suivre mes prêts et doublons | **Collection › Prêts / Doublons** |
| Comprendre ma collection | **Statistiques** : valeur, complétion, rythme de lecture et d'achat, éditeurs, auteurs… |
| Garder MangaCollec à jour | **Écarts entre sources** : choisir qui a raison, puis « Mettre à jour MangaCollec » |
| Sauvegarder, importer, exporter | **Paramètres › Ma collection et données** (CSV, Excel, sauvegarde complète) |
| Savoir s'il existe une nouvelle version | **Paramètres › Application et mises à jour** |
| Signaler un bug ou proposer une idée | **Paramètres › Signaler un problème** : rapport à télécharger, envoyer par e-mail ou ouvrir en ticket GitHub |

Le guide complet des écrans est dans [docs/utilisation.md](docs/utilisation.md).

<p align="center">
  <img src="docs/images/collection-fiche.png" alt="Fiche d'une série avec le détail d'un tome sous la grille" width="70%">
  &nbsp;
  <img src="docs/images/accueil-telephone.png" alt="Accueil sur téléphone" width="22%">
</p>

## Installation

Il faut une machine avec **Docker** (NAS, mini-PC, serveur domestique).

```sh
git clone https://github.com/Damsensei/MangaTrack.git && cd MangaTrack
cp .env.example .env          # facultatif : adresse du site, port…
docker compose up -d --build
```

Ouvrez ensuite `https://<adresse-de-la-machine>:10020` : l'assistant de **première installation**
crée votre compte (aucun mot de passe à préparer), puis vous propose d'ajouter vos premières séries.

Détails (certificat HTTPS, notifications Discord ou e-mail, sauvegardes, Ansible/Semaphore) :
[docs/installation.md](docs/installation.md).

### Mettre à jour

```sh
git pull && docker compose up -d --build
```

Les données sont conservées et le schéma est migré automatiquement (sauvegarde faite juste avant).
Pour être prévenu des nouvelles versions, activez la vérification dans
**Paramètres › Application et mises à jour** (une requête par jour au plus vers GitHub, rien n'est
installé à votre place).

## Sur téléphone

Dès aujourd'hui : ouvrez MangaTrack dans le navigateur du téléphone, puis « Sur l'écran d'accueil »
(iPhone) ou « Installer l'application » (Android). La dernière copie de votre collection reste
consultable sans réseau.

**En préparation** : un mode autonome (le téléphone sans serveur), la synchronisation automatique
téléphone ⇄ serveur, puis des applications Android et iPhone. Feuille de route et principes :
[docs/MOBILE.md](docs/MOBILE.md).

## Respect des sites

MangaTrack lit uniquement des pages et API publiques, lentement, avec les connecteurs que vous
avez activés. Il n'utilise aucune API privée et ne contourne aucune protection anti-robot. C'est
pourquoi il **n'écrit jamais lui-même sur MangaCollec** : il vous ouvre les bonnes pages, vous
validez, puis la synchronisation suivante vérifie. Détails : [docs/sources-et-limites.md](docs/sources-et-limites.md).

## Documentation

| Pour… | Lire |
| --- | --- |
| Utiliser l'application | [Utilisation](docs/utilisation.md) · [Sources et limites](docs/sources-et-limites.md) · [Comparatif](docs/comparatif.md) |
| L'installer et l'exploiter | [Installation](docs/installation.md) · [Configuration](docs/configuration.md) · [Sécurité](docs/SECURITY.md) |
| Suivre son évolution | [Journal des versions](CHANGELOG.md) · [Feuille de route](docs/ROADMAP.md) · [Mobile](docs/MOBILE.md) |
| Contribuer | [Architecture](docs/architecture.md) · [API](docs/API-V4.md) · [Modèle de données](docs/DATA-MODEL.md) · [Connecteurs](docs/CONNECTORS.md) · [Design system](docs/DESIGN-SYSTEM.md) |

L'index de tous les documents est dans [docs/README.md](docs/README.md).

## Développement

```sh
python -m venv .venv && . .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m unittest discover -s tests -t .          # aucun accès réseau
python tools/devserver.py --profile complexe --port 8801   # données fictives
```

Stack : Python 3.13, FastAPI, SQLite ; interface en JavaScript sans build ni dépendance externe,
CSP stricte. Méthode de travail : [docs/DEVELOPMENT-WORKFLOW.md](docs/DEVELOPMENT-WORKFLOW.md).

## Licence

À définir avant publication (aucun fichier `LICENSE` fourni).
