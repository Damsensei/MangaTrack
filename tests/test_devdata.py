"""Jeu de données fictif (tools/devdata.py) : il doit suivre le schéma courant.

Cassé de la v11 à la v15 (insertion positionnelle dans `prices` après l'ajout de `source`) sans
qu'aucun test ne le voie : plus aucune mesure possible sur une grosse collection (audit 2026-12)."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

from app import config, db

ROOT = Path(__file__).resolve().parents[1]


def load_devdata():
    spec = importlib.util.spec_from_file_location("devdata", ROOT / "tools" / "devdata.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DevDataTests(unittest.TestCase):
    def setUp(self):
        self.saved = (config.DATA_DIR, config.DB_PATH, os.environ.get("DATA_DIR"))
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        config.DATA_DIR, config.DB_PATH, data_dir = self.saved
        if data_dir is None:
            os.environ.pop("DATA_DIR", None)
        else:
            os.environ["DATA_DIR"] = data_dir
        db.reset_for_tests()
        self.tmp.cleanup()

    def test_complex_profile_seeds_on_current_schema(self):
        result = load_devdata().seed("complexe", self.tmp.name)
        self.assertGreater(result["volumes"], 500)
        with db.session() as connection:
            prices = connection.execute("SELECT COUNT(*), MIN(source) FROM prices").fetchone()
        self.assertGreater(prices[0], 0)
        self.assertEqual(prices[1], "releve")


if __name__ == "__main__":
    unittest.main()
