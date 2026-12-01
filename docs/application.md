# Le site en application

Le site existe sous deux formes d'application, en plus de la page web.

| Forme | Pour qui | Comment |
|---|---|---|
| Application web installable (PWA) | ordinateur ou téléphone, avec l'API joignable | bouton « Installer l'app » en haut du site |
| Application Windows (`OctroiDeMer.exe`) | un PC Windows, sans rien installer | double-clic : l'API démarre et le site s'ouvre dans sa fenêtre |

## 1. Application web installable (PWA)

Ajoutés au site :
- `ihm/manifest.webmanifest` : nom, icônes, couleurs, ouverture en fenêtre seule ;
- `ihm/sw.js` : le service worker. Il garde l'interface en cache pour qu'elle s'ouvre vite, même hors ligne, mais va toujours chercher les réponses de l'API sur le serveur, pour qu'elles restent à jour ;
- `ihm/icons/` : les icônes, dont une « maskable » pour Android.

Pour l'installer :
1. Lancer l'API : `python -m uvicorn api.main:app`.
2. Ouvrir http://127.0.0.1:8000 dans Chrome ou Edge.
3. Cliquer sur **Installer l'app** (ou utiliser l'icône d'installation dans la barre d'adresse).

L'application apparaît alors dans le menu Démarrer, avec sa propre fenêtre. Hors ligne, elle s'ouvre quand même et affiche un bandeau. La recherche revient avec la connexion.

Sur téléphone, le navigateur exige une adresse en HTTPS. Il faut donc héberger l'API (Render, Railway, la VM de l'université…), puis ouvrir le site depuis le téléphone et choisir **Ajouter à l'écran d'accueil**.

## 2. Application Windows

`app/bureau.py` démarre l'API sur un port libre, puis ouvre le site dans une fenêtre native (pywebview, qui utilise le moteur d'Edge déjà présent dans Windows). Si la fenêtre native n'est pas disponible, le site s'ouvre dans le navigateur.

Pour l'essayer sans construire l'exe :
```
python -m pip install -r app\requirements.txt
python app\bureau.py
```

Pour construire l'exe, double-cliquer sur `app\construire_exe.bat`. On obtient `dist\OctroiDeMer.exe`, un seul fichier d'environ 60 Mo qui contient Python, l'API, la base et le site. Le script finit par un test automatique (`OctroiDeMer.exe --verifier`) : il vérifie que la page s'affiche et que le cas 1 du sujet donne bien la CP/26-599.

L'exe se partage tel quel : rien à installer sur le PC qui le lance. Au premier lancement, Windows peut afficher « Windows a protégé votre ordinateur », parce que l'exe n'est pas signé : cliquer sur **Informations complémentaires**, puis **Exécuter quand même**.

## Pourquoi pas Cordova ou Capacitor

Ces outils emballent la page HTML dans une application mobile, mais pas l'API Python. L'application aurait besoin d'une API hébergée en ligne, et la construire demande le SDK Android. La PWA donne le même résultat pour l'utilisateur (une icône, une fenêtre à part) sans rien de plus, et l'exe couvre le cas d'un PC sans connexion au serveur.
