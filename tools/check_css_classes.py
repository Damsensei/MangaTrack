"""Classes CSS utilisées par le front v4 sans aucune règle dans ses feuilles de style.

Une classe posée par le JS mais jamais stylée est en général un oubli (écran « nu ») : la
revue design 4.0 en a relevé plusieurs. Ce contrôle statique les liste.

Classes lues dans `app/static/v4/**/*.js` (littéraux de chaînes, parties fixes des gabarits) :
- `class: …` dans les attributs de `h(tag, {class: …})` (chaîne, tableau, ternaire) ;
- `el.className = …` / `+= …` ;
- `classList.add|remove|toggle|replace(…)` ;
- `const cls = …` (classes préparées puis passées à `h`) et 2e argument de `icon(nom, "classe")`.
Les chaînes comparées (`mode === "grille"`) sont ignorées ; un nom collé à `${…}` est
dynamique (`lib-density-${d}`) et ignoré aussi.

Règles lues dans `app/static/v4/css/**/*.css` : tout sélecteur `.classe`, commentaires retirés.

Usage : python tools/check_css_classes.py      (code de sortie 1 si une classe manque)
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS_DIR = ROOT / "app" / "static" / "v4"
CSS_DIR = JS_DIR / "css"

# Classes volontairement sans règle : simples crochets d'accroche pour le JS (querySelector,
# closest, délégation d'événements) ou pour les tests. Chaque entrée doit dire pourquoi ;
# une classe qui devrait être stylée n'a rien à faire ici.
ALLOWLIST = {
    # Portée d'écran ou d'onglet, posée à côté d'une classe déjà stylée (.page, .stack) :
    # identifie le conteneur (inspection, sélecteurs ciblés futurs), sans style propre.
    "home": "accueil.js : .page home",
    "serie-page": "serie.js : .page serie-page",
    "achats": "achats.js : .page achats",
    "ajout": "ajout.js : .page ajout",
    "magasin": "magasin.js : .page magasin",
    "budget": "achats-budget.js : .stack budget",
    "plan": "achats-plan.js : .stack plan",
    "calendrier": "achats-calendrier.js : .stack calendrier",
    "achats-suivies": "achats-suivies.js : .stack achats-suivies",
    # Crochets JS : retrouvés par querySelector sur un élément déjà stylé (.row).
    "pub-row": "parametres.js : querySelectorAll('.pub-row') relit les lignes éditeur",
    # Modificateur explicite de la valeur par défaut : .lib-key a déjà la couleur « possédé ».
    "lib-key--owned": "collection-library.js : légende, couleur portée par .lib-key",
}

CLASS_NAME = re.compile(r"-?[A-Za-z_][\w-]*\Z")
CONTEXT = re.compile(
    r"""\bclass\s*:"""                                   # h(tag, {class: …})
    r"""|\bclassName\s*\+?=(?!=)"""                      # el.className = …
    r"""|\bclassList\.(?:add|remove|toggle|replace)\s*\(""" # el.classList.add(…)
    r"""|\b(?:const|let|var)\s+cls\s*=(?!=)"""             # const cls = […]
    r"""|\bicon\s*\(\s*(?:"[^"]*"|'[^']*'|[\w.]+)\s*,"""   # icon("nom", "classe")
)
CLOSE = {"(": ")", "[": "]", "{": "}"}


def _strip_js_comments(source):
    """Retire les commentaires sans toucher aux chaînes (approximation suffisante ici)."""
    out, i, n = [], 0, len(source)
    while i < n:
        c = source[i]
        if c in "\"'`":
            j = _string_end(source, i)
            out.append(source[i:j])
            i = j
        elif source.startswith("//", i):
            j = source.find("\n", i)
            i = n if j < 0 else j
        elif source.startswith("/*", i):
            j = source.find("*/", i + 2)
            i = n if j < 0 else j + 2
        else:
            out.append(c)
            i += 1
    return "".join(out)


def _string_end(source, start):
    """Index juste après la chaîne qui commence en `start` (gabarits `${…}` imbriqués compris)."""
    quote, i, n = source[start], start + 1, len(source)
    while i < n:
        c = source[i]
        if c == "\\":
            i += 2
            continue
        if c == quote:
            return i + 1
        if quote == "`" and source.startswith("${", i):
            i = _expression_end(source, i + 2, "}") + 1
            continue
        i += 1
    return n


def _expression_end(source, start, closer=None):
    """Fin de l'expression commencée en `start` : `closer` au niveau 0, ou `,` `;` `}` `)` `]`
    au niveau 0 quand `closer` est None."""
    stack, i, n = [], start, len(source)
    while i < n:
        c = source[i]
        if c in "\"'`":
            i = _string_end(source, i)
            continue
        if c in CLOSE:
            stack.append(CLOSE[c])
        elif stack and c == stack[-1]:
            stack.pop()
        elif not stack and (c == closer or (closer is None and c in ",;})]\n" and (c != "\n" or _ends_statement(source, i)))):
            return i
        i += 1
    return n


def _ends_statement(source, i):
    """Retour à la ligne de fin d'instruction (pas une expression continuée sur la ligne suivante)."""
    before = source[:i].rstrip()
    after = source[i:].lstrip()
    continuing = ("?", ":", "&&", "||", "+", "(", "[", ",", "=")
    return not (before.endswith(continuing) or after.startswith(continuing) or after.startswith("."))


def _literals(expression):
    """(texte, dynamique_avant, dynamique_après) des parties fixes des chaînes, hors comparaisons."""
    i, n = 0, len(expression)
    while i < n:
        c = expression[i]
        if c not in "\"'`":
            i += 1
            continue
        end = _string_end(expression, i)
        before = expression[:i].rstrip()
        after = expression[end:].lstrip()
        if not (before.endswith(("==", "!=")) or after.startswith(("==", "!="))):
            body = expression[i + 1:end - 1]
            if c == "`":
                parts = re.split(r"\$\{", body)
                for k, part in enumerate(parts):
                    if k:  # retirer le contenu de ${…} jusqu'à l'accolade fermante
                        part = part[_expression_end(part, 0, "}") + 1:]
                    yield part, k > 0, k < len(parts) - 1
            else:
                yield body, False, False
        i = end


def classes_in_js(source):
    """{classe: nombre d'occurrences} pour un fichier JS."""
    source = _strip_js_comments(source)
    found = {}
    for match in CONTEXT.finditer(source):
        start = match.end()
        closer = ")" if match.group(0).rstrip().endswith("(") else None
        expression = source[start:_expression_end(source, start, closer)]
        for text, dynamic_before, dynamic_after in _literals(expression):
            tokens = text.split(" ")
            for k, token in enumerate(tokens):
                if (k == 0 and dynamic_before and token) or (k == len(tokens) - 1 and dynamic_after and token):
                    continue  # fragment collé à ${…} : nom calculé
                if CLASS_NAME.match(token):
                    found[token] = found.get(token, 0) + 1
    return found


def classes_in_css(source):
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.S)
    source = re.sub(r"(\"[^\"]*\"|'[^']*')", '""', source)  # contenu des chaînes (content:, url…)
    source = re.sub(r"url\([^)]*\)", "url()", source)
    selectors = re.findall(r"([^{}]+)\{", source)
    names = set()
    for selector in selectors:
        if selector.strip().startswith("@"):
            continue
        names.update(re.findall(r"\.(-?[A-Za-z_][\w-]*)", selector))
    return names


def used_classes(js_dir=JS_DIR):
    """{classe: [fichiers relatifs]} sur tout le front v4."""
    used = {}
    for path in sorted(js_dir.rglob("*.js")):
        for name in classes_in_js(path.read_text(encoding="utf-8")):
            used.setdefault(name, []).append(path.relative_to(js_dir).as_posix())
    return used


def defined_classes(css_dir=CSS_DIR):
    names = set()
    for path in sorted(css_dir.rglob("*.css")):
        names |= classes_in_css(path.read_text(encoding="utf-8"))
    return names


def missing_classes():
    """{classe: [fichiers]} utilisées sans règle CSS et hors liste blanche."""
    defined = defined_classes()
    return {name: files for name, files in sorted(used_classes().items())
            if name not in defined and name not in ALLOWLIST}


def main():
    missing = missing_classes()
    stale = sorted(name for name in ALLOWLIST if name in defined_classes())
    for name, files in missing.items():
        print(f"{name}\t{', '.join(files)}")
    if stale:
        print("Liste blanche à nettoyer (classes désormais stylées) : " + ", ".join(stale), file=sys.stderr)
    print(f"{len(missing)} classe(s) sans règle CSS.", file=sys.stderr)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
