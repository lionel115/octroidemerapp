"""
Construit l'application de bureau avec PyInstaller.

    python app/construire_exe.py            -> dist/KazOctroi/KazOctroi.exe (dossier, recommandé)
    python app/construire_exe.py --un-fichier -> dist/KazOctroi.exe (un seul fichier)

La version « dossier » démarre plus vite et déclenche moins les antivirus que la version « un seul fichier ».
"""
import os
import subprocess
import sys
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
os.chdir(RACINE)
SEP = os.pathsep                                   # ';' sous Windows, ':' ailleurs
UN_FICHIER = "--un-fichier" in sys.argv


def lancer(*cmd):
    print(">", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True)


print("[1/3] Installation des outils...")
lancer(sys.executable, "-m", "pip", "install", "-q", "-r", "requirements.txt", "-r", "app/requirements.txt")

print("[2/3] Construction (1 à 2 minutes)...")
options = [
    "--noconfirm", "--clean", "--windowed",
    "--onefile" if UN_FICHIER else "--onedir",
    "--name", "KazOctroi",
    "--icon", str(Path("ihm/icons/app.ico")),
    "--paths", ".",
    "--hidden-import", "api.main",
    "--collect-submodules", "uvicorn",
    "--add-data", f"{Path('data/octroi.db')}{SEP}data",
    "--add-data", f"{Path('data/sirene_cache')}{SEP}{Path('data/sirene_cache')}",
    "--add-data", f"ihm{SEP}ihm",
]
lancer(sys.executable, "-m", "PyInstaller", *options, str(Path("app/bureau.py")))

exe = Path("dist") / ("KazOctroi" if UN_FICHIER else "KazOctroi/KazOctroi")
if os.name == "nt":
    exe = exe.with_suffix(".exe")

print("[3/3] Vérification...")
lancer(str(exe), "--verifier")
print(f"\nTerminé : {exe}")
