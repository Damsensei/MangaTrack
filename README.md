# MangaCollec Addon

Compagnon auto-hébergé pour [MangaCollec](https://www.mangacollec.com) : statistiques
détaillées, valeur estimée de la collection, tomes manquants, planning des sorties,
suggestions de séries, liste d'achats, exports Excel et alertes Discord.

L'application lit le **profil public** MangaCollec d'un utilisateur et ajoute ce que le
site ne propose pas (ou seulement en version payante). Elle ne modifie rien sur MangaCollec.

> Projet personnel, **non affilié** à MangaCollec. Voir [Sources et limites](docs/sources-et-limites.md).

## Fonctionnalités

| Écran | Contenu |
| --- | --- |
| **Accueil** | Valeur neuf / occasion, tomes, éditions, complétion, budget pour compléter, rythme d'achat, record mensuel, courbe de croissance, répartitions par éditeur, genre, type, auteur, statut, année de parution, séries les plus grosses, les plus valorisées, les plus populaires et les plus confidentielles, prochaines sorties |
| **Collection** | Éditions ou tomes en tableau triable, couvertures, progression, fiche détaillée par édition (grille des tomes, prix unitaire modifiable) |
| **Manquants** | Tomes parus non possédés des éditions suivies, budget neuf/occasion, sélection multiple → liste d'achats ou relevé de prix |
| **Sorties** | Planning des tomes à paraître regroupé par mois, envoi du planning sur Discord |
| **Idées** | Séries des mêmes auteurs (ex. *Naruto* → *Boruto* via « auteur original »), même univers (ex. *Saint Seiya* → *The Lost Canvas*), éditions liées ; les rééditions sont dans une catégorie séparée, masquée par défaut |
| **À faire** | Liste d'achats : statut (à acheter, commandé, acheté, abandonné), priorité, prix, boutique, note |
| **Réglages** | Synchronisation, alertes Discord, prix moyens, boutiques, classeur complet |

Transverse :

- **Recherche par mots-clés** sur tous les écrans : `naruto editeur:kana genre:shonen -statut:terminée prix>10 annee:2024`.
- **Export Excel** de chaque tableau tel qu'affiché (filtres et tri compris) et **envoi par e-mail** si un SMTP est configuré.
- **Boutiques** : liens directs (Amazon, FNAC, Bazar du Manga, Leboncoin, Vinted, configurables) et relevé de prix **à la demande**.
- **Alertes Discord** : rappel J-7 (précommande) et jour J pour les tomes des éditions suivies, annonce des nouveaux tomes.
- **Interface mobile** (barre d'onglets, tableaux en cartes), installable comme application (manifeste web).
- **Connexion par mot de passe** (scrypt, cookie signé, limitation des essais), HTTPS par Caddy.

## Démarrage rapide

```sh
cp .env.example .env              # renseigner MANGACOLLEC_USER et SITE_ADDRESS
docker compose build
sudo install -d -m 700 /etc/mangacollec-addon
docker run --rm --user root -v /etc/mangacollec-addon:/bootstrap mangacollec-addon:local \
  python init_secrets.py --directory /bootstrap --owner 10001
docker compose up -d
```

Ouvrir `https://<SITE_ADDRESS>:10020`, utilisateur `admin`, mot de passe dans
`/etc/mangacollec-addon/admin_password`. La première synchronisation démarre seule.

Le détail (certificat, Discord, e-mail, Ansible/Semaphore, sauvegarde) est dans
[docs/installation.md](docs/installation.md).

## Documentation

- [Installation et exploitation](docs/installation.md)
- [Utilisation](docs/utilisation.md) — écrans, syntaxe de recherche, exports
- [Configuration](docs/configuration.md) — variables d'environnement et réglages
- [Architecture](docs/architecture.md) — modules, modèle de données, synchronisation
- [Sources et limites](docs/sources-et-limites.md) — d'où viennent les données, valorisation, boutiques
- [Journal des versions](CHANGELOG.md)

## Développement

```sh
python -m venv .venv && . .venv/bin/activate      # Windows : .venv\Scripts\activate
pip install -r requirements.txt httpx
python -m unittest discover -s tests -t . -v
```

Stack : Python 3.13, FastAPI, SQLite, openpyxl ; interface en JavaScript sans build ni
dépendance externe. Les tests n'utilisent pas le réseau (pages MangaCollec factices).

## Licence

À définir avant publication (aucun fichier `LICENSE` fourni).
