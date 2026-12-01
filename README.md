# Kaz Octroi, projet 2 M2 MIAGE

**Kaz Octroi** indique à un importateur guadeloupéen s'il peut être exonéré d'octroi de mer, sur quels biens et pour combien.

## Équipe

| Membre | Rôle | Ce qu'il ou elle a fait |
|---|---|---|
| Maëlle | Cheffe de projet | planning, cas de test, référente métier, soutenance |
| Noah | Données | extraction des PDF, nettoyage du tarif, rapport des anomalies |
| Lionel | Modèle | MCD, MLD, schéma SQL, chargement, requête unique |
| Charles | API | routes FastAPI, appel à l'API Recherche d'entreprises, tests, bonus historique |

## Avancement

- [x] J1 : Extraction : script + CSV
- [x] J2 : Modèle : MCD, MLD, base SQLite chargée
- [x] J3 : API (3 routes) + site branché
- [x] J4 : Finalisation : bonus historique, README, soutenance

## Lancer

Python 3.10+ et `pdftotext` (poppler) sont nécessaires.

```
pip install -r requirements.txt
python extraction/extract.py   # corpus/ -> data/csv/ + data/rapport_extraction.md
python db/load.py              # data/csv/ -> data/octroi.db
python -m uvicorn api.main:app --reload   # site sur http://127.0.0.1:8000, doc sur /docs
python -m pytest -v            # cas de test
```

La base `data/octroi.db` est déjà dans le dépôt : pour lancer l'API, les deux premières commandes ne sont pas obligatoires.

## Contenu

```
corpus/       fichiers fournis (délibérations PDF, tarif 2024)
extraction/   script d'extraction
data/csv/     CSV produits
db/           schema.sql, load.py, requete_unique.sql
api/          FastAPI : main.py (routes), service.py (règles), sirene.py (API Recherche d'entreprises)
tests/        cas de test du sujet + tests du bonus
docs/         MCD, modele.md, api.md, application.md, openapi.json, resultats_tests.txt
ihm/          le site (servi par l'API), installable en application (PWA) ; ihm/img/ : photo de l'écran de lancement
app/          application Windows : bureau.py + construire_exe.py
mobile/       application Android (Cordova), construite par GitHub Actions
```

## Extraction (J1)

| CSV | Lignes |
|---|---:|
| deliberations | 14 (dont 7 abrogées, citées dans l'annexe I) |
| activites | 134 |
| lignes_exoneration | 7 591 |
| tarif | 9 988 |
| modifications | 8 (7 abrogations, 1 prorogation) |
| anomalies | 118 |

Principales anomalies : cellules NAF fusionnées dans les CP, codes NAF écrits de trois façons (0113Z, 01.13Z, 01.13Y), taux du tarif en texte (« 2,5 »), une formule Excel à la place d'un taux, lignes EX, codes à 10 chiffres, un doublon, et 60 codes NC des délibérations absents du tarif 2024. Le détail est dans `data/rapport_extraction.md`.

Pour vérifier l'annexe III, on compare deux outils : pdftotext trouve 7 543 codes, pdfplumber en extrait 7 542. L'écart vient d'un code cité dans une désignation.

## Modèle (J2)

Voir `docs/modele.md` et `docs/mcd.png`.

## API (J3)

Trois routes : éligibilité par SIREN, recherche d'exonération, simulation. Le fonctionnement, nos choix, les exemples et les limites sont dans `docs/api.md`.

Les 8 cas de test du sujet passent, sur 32 tests au total (`docs/resultats_tests.txt`).

## Bonus équipe 3 : historique

Le défi : retracer les abrogations (annexe I d'AP/25-15) et les prorogations (CP/26-220), et répondre « à telle date ».

Le modèle du J2 le permettait déjà, puisque `modification` garde chaque abrogation et prorogation sans écraser les dates d'origine. Nous avons ajouté :

- `GET /deliberations/{numero}/historique?date=…` : la chronologie (adoption, publication, entrée en vigueur, prorogation, fin prévue, fin réelle, abrogation) et le statut à la date demandée : en vigueur, pas encore en vigueur, expirée, abrogée ou inconnu ;
- `GET /exonerations/historique?code_nc=…&naf=…&date=…` : les périodes pendant lesquelles un bien a été exonéré pour une activité ;
- sur le site, un bloc « Historique » avec une frise et la réponse en une phrase ;
- 6 tests.

Exemple : `GET /deliberations/CP/25-456/historique?date=2026-11-03` répond « Le 03/11/2026, CP/25-456 est en vigueur (jusqu'au 31/01/2027, grâce à la prorogation par CP/26-220). Sans CP/26-220, elle aurait expiré le 31/07/2026. »

## Le site

1. On saisit un SIREN ou un SIRET (le code NC, la valeur CAF et la date sont facultatifs).
2. Si l'entreprise n'est pas éligible, la raison s'affiche sous le formulaire et on s'arrête là.
3. Si elle est éligible, une animation verte l'annonce, puis une deuxième page s'ouvre : les produits exonérés pour son activité, un champ de valeur CAF par produit avec le total de l'économie, les délibérations et les démarches. « ← Nouvelle recherche » (ou le bouton retour) ramène au formulaire.

La recherche en cours est gardée dans le navigateur (7 jours) : si on ferme l'onglet ou l'application, on retrouve la même page, les mêmes valeurs saisies et la même position.

## Application

Le site s'installe comme une application (bouton « Installer l'app », PWA). Il existe aussi en application Windows : `python app\construire_exe.py` produit `dist\KazOctroi\KazOctroi.exe`, qui lance l'API et ouvre le site dans sa propre fenêtre. Une application Android (Cordova) est construite automatiquement par GitHub : l'APK se télécharge dans l'onglet Actions.

Dans l'application installée, un écran de lancement animé s'affiche à l'ouverture (5,6 s, un appui le passe). Sur Android, le bouton retour ramène au formulaire et la barre d'état prend les couleurs de l'application. Le détail est dans `docs/application.md`.

## Limites connues

- **Tarif 2026 non fourni (limite non résolue).** La CP/26-606 modifie le tarif 2026, que nous n'avons pas. Nous l'appliquons par-dessus le tarif 2024 à partir du 01/11/2026. Pour les 60 codes NC 2025 absents du tarif 2024, l'économie n'est pas calculée.
- **Lignes EX.** On retient le taux normal et on signale qu'un sous-cas dérogatoire existe, sans le choisir : il faudrait demander une caractéristique du bien.
- **Date de début des CP.** Quand le texte ne la donne pas, on prend la date de publication.
- **Établissements de santé.** Ils sont reconnus par leur NAF 86.xx, ce qui reste à confirmer par la Région.
- **Délibérations abrogées.** On ne connaît que leur numéro et leur date d'abrogation. Avant le 01/08/2025, leur statut est « inconnu ».

## Pour tester

- Site : `522 754 852` (BETON PLUS, éligible), `269 710 877` (CH de Basse-Terre, santé), `983 502 774` (STELLARIUS, non éligible).
- Historique : CP/25-456 au 03/11/2026 (en vigueur grâce à la prorogation), puis au 15/02/2027 (expirée) ; AP/23-30 au 01/09/2025 (abrogée).
