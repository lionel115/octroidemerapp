# Le site en application

Le site existe sous trois formes d'application, en plus de la page web.

| Forme | Pour qui | Comment |
|---|---|---|
| Application web installable (PWA) | ordinateur ou téléphone, avec l'API joignable | bouton « Installer l'app » en haut du site |
| Application Android (`OctroiDeMer.apk`, Cordova) | un téléphone Android, l'API tournant sur un PC du même Wi-Fi ou sur un serveur | installer l'APK construit par GitHub |
| Application Windows (`OctroiDeMer.exe`) | un PC Windows, sans rien installer | lancer l'exe : l'API démarre et le site s'ouvre dans sa fenêtre |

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

Pour construire l'application :
```
python app\construire_exe.py
```
On obtient le dossier `dist\OctroiDeMer\`, qui contient `OctroiDeMer.exe` et ses fichiers (Python, l'API, la base, le site). C'est ce dossier qu'on copie ou qu'on zippe pour le partager : rien à installer sur le PC qui le lance. Le script finit par un test automatique (`OctroiDeMer.exe --verifier`) : il vérifie que la page s'affiche et que le cas 1 du sujet donne bien la CP/26-599.

`python app\construire_exe.py --un-fichier` produit à la place un seul `dist\OctroiDeMer.exe` d'environ 60 Mo. Il est plus pratique à envoyer, mais plus lent au démarrage, et les antivirus le signalent plus souvent.

**Antivirus.** Un exe construit avec PyInstaller n'est pas signé. Certains antivirus (Avast : « IDP.Generic ») le bloquent par précaution, même s'il est sain. C'est une fausse alerte connue de PyInstaller. Dans ce cas, restaurer le fichier depuis la quarantaine et ajouter le dossier `dist` aux exceptions. Au premier lancement, Windows peut aussi afficher « Windows a protégé votre ordinateur » : cliquer sur **Informations complémentaires**, puis **Exécuter quand même**.

## 3. Application Android (Cordova)

Le dossier `mobile/` contient le projet Cordova :
- `config.xml` : nom, identifiant, icônes, écran de démarrage, accès réseau ;
- `preparer.js` : copie le site (`ihm/`) dans `www/` et y ajoute `config.js` ;
- `src/config.js` : au premier lancement, demande l'adresse de l'API, la teste, puis la garde en mémoire. Un bouton « Serveur » permet de la changer ;
- `res/android/` : les icônes et l'écran de démarrage.

L'API Python ne tourne pas sur le téléphone : l'application l'appelle sur le réseau. C'est pour cela que l'API accepte les appels venant d'une autre origine (CORS, en lecture seule).

### Obtenir l'APK

On ne le construit pas sur nos PC : il faudrait Android Studio et le SDK Android. GitHub le construit à chaque modification de `ihm/` ou de `mobile/` (`.github/workflows/apk-android.yml`) :
1. sur GitHub, ouvrir l'onglet **Actions**, puis la dernière exécution **APK Android** ;
2. en bas, dans **Artifacts**, télécharger **OctroiDeMer-apk** (un zip contenant `OctroiDeMer.apk`) ;
3. pour une étiquette `v1.0`, l'APK est aussi joint à la **Release** du dépôt.

Pour le construire soi-même, avec Android Studio installé : `cd mobile`, `npm install`, puis `npm run apk`.

### L'utiliser

1. Sur le PC, lancer l'API pour le réseau local : `python -m uvicorn api.main:app --host 0.0.0.0 --port 8000`. Si Windows le demande, autoriser l'accès au réseau privé.
2. Noter l'adresse IPv4 du PC (`ipconfig`, par exemple 192.168.1.20).
3. Sur le téléphone, connecté au même Wi-Fi : copier l'APK, l'ouvrir et autoriser l'installation depuis cette source.
4. Au premier lancement, entrer `http://192.168.1.20:8000`, puis **Tester et enregistrer**.

L'APK est une version de démonstration (« debug »), signée automatiquement. Pour le Play Store, il faudrait une version signée avec une clé propre au projet.

### Limite

Un réseau public (université, café) bloque souvent les appels entre appareils. Pour une démo fiable, utiliser un partage de connexion depuis le téléphone, ou une API hébergée sur un serveur.
