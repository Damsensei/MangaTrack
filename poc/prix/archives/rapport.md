# Archives et données ouvertes — prix par ISBN (tests du 26/12/2026)

Scripts de test : scratchpad `scripts/cc.py`, `scripts/rob.py` (hors dépôt). ISBN test : 9782505117438.

| Voie | Accès | Fraîcheur | Amazon | FNAC | Cultura | BDfugue | Bazar du Manga | Google Books |
|---|---|---|---|---|---|---|---|---|
| Common Crawl (CDX + WARC) | gratuit, index souvent en 504 | crawl ~4 semaines, couverture aléatoire | non (CCBot interdit) | parfois (JSON-LD), mais URL `aNNNN` sans ISBN | non (403) | non vérifié (504) | non (503) | sans prix |
| Wayback Machine (URL exacte) | gratuit, préfixes souvent hors ligne | mois à années | non (captcha archivé) | rarement | oui si capturé (URL contient l'EAN) | oui si capturé (`/<titre>-tome-N`, JSON-LD 7,3) | non | — |
| Web Data Commons | dumps annuels, « research only » | 10/2024 | — | — | — | — | — | — |
| archive.today, caches moteurs | pas d'API / disparus | — | — | — | — | — | — | — |
| Open Library, Wikidata, data.gouv | gratuit | — | pas de prix de vente | | | | | |

Pour Boruto t.18 : aucune capture sur les 6 sources.
« Save Page Now » (faire chercher la page par l'Internet Archive) : écarté, c'est un proxy.

Verdict : utilisable seulement en repli « dernier prix archivé, daté » pour BDfugue et Cultura (Wayback, URL
exacte) ; pas pour un prix frais à la demande.

Sources : index.commoncrawl.org/collinfo.json ;
web.archive.org/web/20251018103704/https://www.bdfugue.com/boruto-tome-1 ;
web.archive.org/web/20260208223755/https://www.cultura.com/p-boruto-two-blue-vortex-tome-4-9782505130093.html ;
webdatacommons.org/structureddata/ ; amazon.fr/robots.txt ; bdfugue.com/robots.txt.
