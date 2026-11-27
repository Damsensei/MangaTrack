# Journal des versions

## 1.3.0 — 2026-11-28

- Structure de page commune : en-tête (titre, résumé, actions), recherche intégrée à la page,
  panneau **Filtres** en listes déroulantes (éditeur, genre, type, parution, auteur, suivi)
  avec compteurs et filtres actifs retirables.
- **Fiche série** au clic : éditions en grilles de tomes, univers (extras et dérivés avec
  leurs grilles), extras à trouver.
- **Manquants groupés par série** (par défaut) avec grille, coût, épuisement et tri ; vue liste conservée.
- Accueil allégé : répartitions et classements regroupés dans deux cartes à sélecteur.
- « Éditeur inconnu » au lieu de « ? ».
- `docs/PROMPT-PRODUIT.md` : prompt produit évolutif.

## 1.2.0 — 2026-11-28

- Onglet « Budget » : budget mensuel, dépenses réelles (date d'achat), commandé, sorties du
  mois, reste, prévisionnel 6 mois, historique 12 mois.
- Plan d'achat automatique dans le budget : sorties du mois, risque d'épuisement, éditions
  presque complètes, rattrapage ; ajout en un clic à la liste.
- Badge « ⚠ épuisement » sur les tomes manquants des éditions en arrêt de commercialisation.
- Pile à lire : « lu jusqu'au tome N » par édition, nombre et valeur des tomes non lus.
- Calendrier des sorties (.ics) sur une adresse secrète révocable.
- Discord : récapitulatif budget le 1er du mois.
- États de collection : ★ collection complète (série + databooks, guides, hors-séries,
  dérivés), ✓ série complète, ↻ à jour, ◌ incomplète ; filtres avec compteurs, badges,
  bande de couleur ; extras rangés sous leur série principale avec la liste de l'univers.

## 1.1.0 — 2026-11-27

- Assistant de première installation (compte, pseudo, Discord) ; aucun secret à préparer.
- Collection regroupée par série, dépliable pour voir les éditions.
- Fiche d'édition : mangas liés avec l'état dans la collection ; idées marquées « déjà possédé ».
- Accueil : évolution des achats (jour, semaine, mois, année ; tomes ou €), cumul, journal des ajouts.
- Onglet « Prix » : recherche multi-boutiques par ISBN ou « série tome N » avec aperçu
  (BDfugue, Vinted), repli par moteur (API Brave, opérateurs `site:`/guillemets) pour les
  sites bloqués, lien « Chercher via Google », filtre regex ISBN / tome, cache 6 h.

## 1.0.0 — 2026-11-27

Première version.

- Synchronisation du profil public MangaCollec (collection, séries, auteurs) avec cache et planification nocturne.
- Tableau de bord : valeur neuf/occasion, complétion, rythme, répartitions et classements.
- Collection, manquants, planning des sorties, idées de séries, liste d'achats.
- Recherche par mots-clés et filtres `champ:valeur`, `prix>`, `tome<`.
- Exports Excel par tableau et classeur complet ; envoi par e-mail (SMTP).
- Liens boutiques et relevé de prix à la demande (JSON-LD).
- Alertes Discord : rappels de sortie, nouveaux tomes, planning.
- Connexion par mot de passe, HTTPS Caddy, interface mobile installable.
