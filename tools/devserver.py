"""Serveur de développement isolé avec un jeu de données fictif.

Usage : python tools/devserver.py --profile complexe --port 8801
Connexion : admin / motdepasse-dev (cookie non sécurisé, HTTP local). Aucun connecteur actif.
Chaque lancement repart d'une base neuve dans un dossier temporaire.
"""
import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", default="complexe")
    parser.add_argument("--port", type=int, default=8801)
    parser.add_argument("--data-dir", default=None)
    args = parser.parse_args()
    data_dir = args.data_dir or tempfile.mkdtemp(prefix=f"manga-{args.profile}-")
    seeded = subprocess.run([sys.executable, str(ROOT / "tools" / "devdata.py"), "--profile", args.profile, "--data-dir", data_dir],
                            cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    print(seeded.stdout.strip() or seeded.stderr.strip(), flush=True)
    env = {**os.environ, "DATA_DIR": data_dir, "SCHEDULER_ENABLED": "false", "COOKIE_SECURE": "false",
           "ADMIN_USER": "admin", "ADMIN_PASSWORD": "motdepasse-dev", "SESSION_SECRET": "d" * 40, "MANGACOLLEC_USER": ""}
    print(f"http://127.0.0.1:{args.port}  (admin / motdepasse-dev)", flush=True)
    subprocess.run([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(args.port)], cwd=ROOT, env=env)
