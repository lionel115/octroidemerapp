"""
Application de bureau : lance l'API en arrière-plan et ouvre le site dans une vraie fenêtre.

    python app/bureau.py               ouvre l'application
    python app/bureau.py --navigateur  ouvre le site dans le navigateur à la place
    python app/bureau.py --verifier    démarre l'API, fait une recherche de test, puis s'arrête

Une fois empaquetée (python app/construire_exe.py), c'est le même programme : OctroiDeMer.exe.
"""
import json
import os
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

# en .exe sans console, stdout et stderr n'existent pas : uvicorn ne doit pas planter en écrivant dedans
for flux in ("stdout", "stderr"):
    if getattr(sys, flux) is None:
        setattr(sys, flux, open(os.devnull, "w"))

RACINE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(RACINE))
TITRE = "Octroi de mer — simulateur d'exonération"


def port_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def demarrer_api():
    import uvicorn
    from api.main import app

    port = port_libre()
    serveur = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", log_config=None))
    threading.Thread(target=serveur.run, daemon=True).start()
    for _ in range(150):                       # on attend que l'API réponde (15 s max)
        try:
            socket.create_connection(("127.0.0.1", port), 0.2).close()
            return serveur, f"http://127.0.0.1:{port}"
        except OSError:
            time.sleep(0.1)
    raise RuntimeError("L'API n'a pas démarré")


def verifier(url):
    """Le site s'affiche, et le cas 1 du sujet donne CP/26-599 (23.61Z, excavateur, 03/11/2026)."""
    q = "/exonerations?code_nc=84295210&naf=23.61Z&date=2026-11-03"
    with urllib.request.urlopen(url + q, timeout=10) as r:
        rep = json.load(r)
    with urllib.request.urlopen(url + "/", timeout=10) as r:
        page = r.status == 200 and "Vérifier mon éligibilité" in r.read().decode("utf-8")
    ok = page and rep["statut"] == "EXONERE" and rep["deliberations_applicables"][0]["deliberation"] == "CP/26-599"
    print(("OK" if ok else "ÉCHEC") + " : " + rep["explication"][0])
    return ok


def main():
    serveur, url = demarrer_api()
    if "--verifier" in sys.argv:
        ok = verifier(url)
        serveur.should_exit = True
        sys.exit(0 if ok else 1)

    if "--navigateur" not in sys.argv:
        try:
            import webview
            webview.create_window(TITRE, url + "/?source=bureau", width=1220, height=860, min_size=(380, 560),
                                  background_color="#fbf4e4", text_select=True)
            webview.start()
            serveur.should_exit = True
            return
        except Exception as exc:                # pas de moteur de fenêtre : on se rabat sur le navigateur
            print(f"Fenêtre native indisponible ({exc}), ouverture dans le navigateur.")

    import webbrowser
    webbrowser.open(url)
    print(f"Application lancée sur {url} — fermer cette fenêtre pour arrêter.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        serveur.should_exit = True


if __name__ == "__main__":
    main()
