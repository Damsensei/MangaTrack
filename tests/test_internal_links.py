"""Liens internes du front v4 : chaque rubrique des Paramètres et chaque onglet d'Achats visé par un
lien existe. Sans réseau ni navigateur (lecture des sources). L'audit 2026-12 a trouvé un lien vers
une rubrique inexistante (#/parametres/boutiques) et huit liens vers des adresses périmées."""
import re
import unittest
from pathlib import Path

PAGES = Path(__file__).resolve().parents[1] / "app" / "static" / "v4"


def sources():
    return {p: p.read_text(encoding="utf-8") for p in PAGES.rglob("*.js")}


def ids(path, const):
    text = (PAGES / path).read_text(encoding="utf-8")
    block = re.search(const + r"\s*=\s*\[(.*?)\n\];", text, re.S).group(1)
    return set(re.findall(r'\{\s*id:\s*"([a-z-]+)"', block))


def targets(text, section):
    """Rubriques visées : "#/<section>/<id>" écrit en dur ou href("/<section>", "<id>")."""
    found = set(re.findall(rf'#/{section}/([a-z-]+)', text))
    found |= set(re.findall(rf'href\("/{section}",\s*"([a-z-]+)"', text))
    return found


class InternalLinkTests(unittest.TestCase):
    def test_settings_links_target_existing_sections(self):
        sections = ids("pages/parametres.js", "const SECTIONS")
        for path, text in sources().items():
            missing = targets(text, "parametres") - sections
            self.assertFalse(missing, f"{path.name} : rubriques inexistantes {sorted(missing)}")

    def test_purchase_links_target_existing_tabs(self):
        tabs = ids("pages/achats.js", "const TABS")
        for path, text in sources().items():
            missing = targets(text, "achats") - tabs
            self.assertFalse(missing, f"{path.name} : onglets inexistants {sorted(missing)}")

    def test_no_outdated_addresses(self):
        for path, text in sources().items():
            if path.name == "router.js":
                continue  # alias de compatibilité pour les anciens favoris
            self.assertNotIn("periode", text, path.name)  # Statistiques lit from/to, pas « periode »


if __name__ == "__main__":
    unittest.main()
