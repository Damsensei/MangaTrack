# Journal des versions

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
