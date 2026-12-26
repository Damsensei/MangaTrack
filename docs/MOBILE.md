# MangaTrack sur téléphone

> **Statut : en préparation.** Seule l'étape 1 est disponible aujourd'hui. Les étapes suivantes
> sont décrites ici pour cadrer le travail ; elles apparaîtront dans
> **Paramètres › Application et mises à jour** quand elles seront prêtes.

## Feuille de route

| Étape | Statut | Ce que ça apporte |
| --- | --- | --- |
| 1. Application web installable (PWA) | ✅ Disponible | Le site, installé sur l'écran d'accueil : plein écran, icône, consultation hors ligne de la dernière copie, coches de lecture et de possession mises en file hors ligne puis envoyées au retour du réseau. **Nécessite votre serveur MangaTrack.** |
| 2. Mode autonome sur le téléphone | 🛠 En préparation | MangaTrack fonctionne sur le téléphone seul, sans serveur : collection, lecture, achats, budget enregistrés sur l'appareil. |
| 3. Synchronisation téléphone ⇄ serveur | 🛠 En préparation | Si vous avez les deux, chacun envoie ses changements à l'autre. Un même élément modifié des deux côtés devient un écart à arbitrer. |
| 4. Applications Android et iPhone | 🔜 À venir | Applications des stores, même interface, scan natif des codes-barres, notifications de sorties. |

## Installer dès aujourd'hui (étape 1)

1. Sur le téléphone, ouvrez l'adresse de votre MangaTrack (la même que sur l'ordinateur) et connectez-vous.
2. **iPhone / iPad (Safari)** : bouton Partager › « Sur l'écran d'accueil ».
   **Android (Chrome)** : menu ⋮ › « Installer l'application ».
3. L'icône MangaTrack apparaît avec vos autres applications.

Le téléphone doit pouvoir joindre le serveur (même réseau Wi-Fi, ou VPN / accès distant que vous
avez mis en place). Sans réseau, la dernière copie reste consultable.

## Principes retenus pour les étapes 2 à 4

Ces choix guident le développement ; ils ne sont pas encore implémentés.

### Une seule interface

L'interface actuelle (`app/static/v4`, JavaScript sans build) est déjà pensée mobile d'abord et
installable. Les étapes 2 à 4 la réutilisent telle quelle plutôt que d'écrire une deuxième
application. Les applications des stores (étape 4) l'embarqueront dans une coque native
(type Capacitor) qui ajoute caméra, notifications et stockage durable.

### Mode autonome : la logique métier sur l'appareil

Aujourd'hui, les calculs (collection effective, manquants, budget, plan d'achat) sont faits par le
serveur Python (`app/catalog.py`, `app/purchases.py`…). Pour fonctionner sans serveur, le
téléphone doit :

- stocker toute la base sur l'appareil (IndexedDB, ou SQLite dans l'application native) ;
- exécuter la même logique. Pistes étudiées : porter les modules de calcul en JavaScript, ou
  exécuter le code Python existant dans le navigateur (WebAssembly). Le choix sera fait sur un
  prototype, en mesurant le temps de démarrage sur un téléphone d'entrée de gamme.

Les connecteurs (MangaCollec, AniList, boutiques) restent soumis aux mêmes règles qu'aujourd'hui :
désactivés par défaut, pages et API publiques uniquement, aucun contournement anti-robot.

### Synchronisation : journal de changements

- Chaque appareil (serveur, téléphone) tient un **journal de changements** horodaté
  (élément, champ, valeur, appareil). Le serveur fournit déjà la base : la version des données
  (`ETag` de `/api/data`) et la file d'écritures hors ligne (`core/offline.js`).
- À la reconnexion, chaque côté envoie les changements que l'autre n'a pas vus.
- **Conflit** (même élément modifié des deux côtés depuis la dernière synchronisation) : aucune
  fusion silencieuse. L'écart est présenté comme dans « Écarts entre sources » (garder le téléphone,
  garder le serveur, ignorer).
- Appairage : un code ou QR code affiché par le serveur, valable quelques minutes ; jeton propre
  à l'appareil, révocable depuis le serveur.

### Mises à jour

- Serveur : **Paramètres › Application et mises à jour** consulte les versions publiées sur
  GitHub (connecteur « GitHub (mises à jour) », désactivé par défaut, au plus une vérification par
  jour). Rien n'est installé automatiquement : la mise à jour reste celle du déploiement.
- PWA : le service worker récupère la nouvelle version de l'interface au chargement suivant.
- Applications des stores : mises à jour par le store ; l'application vérifie que la version du
  serveur appairé est compatible avant de synchroniser.

## Questions ouvertes

- Hébergement des applications des stores (comptes développeur Apple et Google).
- Taille maximale de collection à garantir en mode autonome (objectif : 10 000 tomes).
- Chiffrement de la copie locale sur l'appareil.
