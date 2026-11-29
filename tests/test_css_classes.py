"""Contrôle statique du front v4 : toute classe posée par le JS a une règle CSS (hors liste
blanche commentée de tools/check_css_classes.py). Sans réseau ni navigateur."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("check_css_classes", ROOT / "tools" / "check_css_classes.py")
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)


class ExtractionTests(unittest.TestCase):
    def test_js_contexts_literals_and_dynamic_parts(self):
        source = """
        h("div", { class: "card a-b", text: "pas une classe" });
        h("li", { class: ["row", on && "is-on", mode === "grille" ? "g" : "l"] });
        el.className = `lib-results lib-density-${d} fixe`;
        el.classList.toggle("is-open", open);
        const cls = ["btn", big && `btn--${size}`];
        icon("check", "vol-check");
        // h("div", { class: "commentee" })
        """
        found = set(check.classes_in_js(source))
        self.assertEqual(found, {"card", "a-b", "row", "is-on", "g", "l", "lib-results", "fixe", "is-open", "btn", "vol-check"})

    def test_css_selectors_without_comments_or_values(self):
        css = """/* .commentee { } */
        .a, .b:hover > .c::after { background: url(x.png); width: .5rem; }
        @media (max-width: 40rem) { .d { content: ".e"; } }"""
        self.assertEqual(check.classes_in_css(css), {"a", "b", "c", "d"})


class CssCoverageTests(unittest.TestCase):
    def test_allowlist_entries_are_documented(self):
        for name, reason in check.ALLOWLIST.items():
            self.assertTrue(reason.strip(), name)

    def test_allowlist_has_no_styled_class(self):
        styled = sorted(set(check.ALLOWLIST) & check.defined_classes())
        self.assertEqual(styled, [], "Classes stylées à retirer de la liste blanche")

    def test_every_js_class_has_a_css_rule(self):
        missing = check.missing_classes()
        self.assertEqual(missing, {}, "Classes sans règle CSS (python tools/check_css_classes.py) : "
                         + ", ".join(sorted(missing)))


if __name__ == "__main__":
    unittest.main()
