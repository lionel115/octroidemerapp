# API

## Lancer

```
pip install -r requirements.txt
python -m uvicorn api.main:app --reload
```

- Site : http://127.0.0.1:8000
- Documentation interactive (Swagger) : http://127.0.0.1:8000/docs
- Spécification OpenAPI : `docs/openapi.json` (ou `/openapi.json`)

Tests : `python -m pytest -v`

## Les 3 routes du sujet

### 1. Éligibilité d'une entreprise

`GET /entreprises/{siren}/eligibilite`

L'API interroge l'API Recherche d'entreprises (gratuite, sans clé), puis vérifie trois points :

1. l'entreprise est active ;
2. elle a un établissement actif en Guadeloupe. Le code postal doit commencer par 971, sauf 97133 (Saint-Barthélemy) et 97150 (Saint-Martin), qui ne relèvent pas de la Région ;
3. son code NAF fait partie des activités agréées (annexe II d'AP/25-15) ou d'une délibération sectorielle en vigueur.

Une activité de santé (NAF 86.xx) est rattachée à la catégorie « établissements de santé » de la CP/25-456.

```
GET /entreprises/983502774/eligibilite
→ STELLARIUS, 62.02A, active, 97160, "eligible": false
  "L'activité 62.02A ne figure pas parmi les activités agréées…"
```

### 2. Recherche d'exonération

`GET /exonerations?code_nc=…&naf=…&date=…`. Pour un bénéficiaire sans code NAF, on remplace `naf` par `categorie=ETAB_SANTE`.

La route renvoie les délibérations qui s'appliquent au bien pour cette activité à la date d'importation, avec le taux appliqué, la date de fin (prorogation comprise) et le taux OME normal du tarif.

```
GET /exonerations?code_nc=8429 52 10&naf=23.61Z&date=03/11/2026
→ "statut": "EXONERE", "taux_ome": 7, "taux_applique": 0, CP/26-599 jusqu'au 30/09/2027
```

### 3. Simulation

`POST /simulations`

```json
{ "naf": "01.13Z", "date_importation": "2026-11-03",
  "lignes": [ { "code_nc": "3920 10 24", "valeur_caf": 20000 } ] }
```

La route renvoie l'OM dû sans dossier, l'OM dû avec dossier, le manque à gagner et le détail par ligne.

- économie = valeur CAF × (taux OME − taux appliqué) / 100
- l'OMR (2,5 %) est compté dans les deux montants, car il reste dû.

### Routes en plus

| Route | Pourquoi |
|---|---|
| `GET /entreprises/{siren}/produits` | Utilisée par le site : éligibilité, puis liste des produits exonérés pour l'activité, filtrable par code NC |
| `GET /deliberations` | Liste des délibérations avec leur période de vigueur réelle |
| `GET /categories` | Catégories de bénéficiaires sans NAF |
| `GET /deliberations/{numero}/historique` | Bonus : chronologie d'une délibération et statut à une date |
| `GET /exonerations/historique` | Bonus : périodes d'exonération d'un bien pour une activité |
| `GET /` | Le site (`ihm/index.html`) |

## Comment l'API décide

Tout repose sur la requête du J2 (`db/requete_unique.sql`). Une délibération s'applique à la date D si toutes ces conditions sont vraies :

- D est après sa date de début ;
- D est avant sa date de fin **réelle**, c'est-à-dire après prorogation (vue `v_deliberation_vigueur`) ;
- elle n'est pas abrogée à la date D ;
- la ligne elle-même est valable à D (colonnes NAF 2008 jusqu'au 31/12/2026, NAF 2025 ensuite).

Si plusieurs délibérations s'appliquent, on garde le taux le plus bas.

**Expliquer pourquoi.** Quand rien ne s'applique, l'API relance la même requête sans le filtre de date, puis regarde ce qui bloque : une délibération expirée (« CP/25-270 a expiré le 30/04/2026 »), abrogée, pas encore en vigueur, ou un bien exonéré pour d'autres activités seulement (« exonéré pour 41 autres bénéficiaires, pas 23.61Z »).

**Avertissement.** Chaque réponse rappelle que c'est une estimation : l'exonération n'est acquise qu'avec un dossier déposé avant le dédouanement, et l'OMR reste dû.

## Nos choix

| Choix | Raison |
|---|---|
| **FastAPI** | La documentation OpenAPI est générée automatiquement à partir du code (exigence du J3). La validation des entrées est automatique et renvoie un code 422 avec un message clair. |
| **SQLite** | Un seul fichier, rien à installer, suffisant pour ~20 000 lignes en lecture. Le schéma est standard et passerait sur PostgreSQL sans changement. |
| **Couche `service.py` séparée** | Les règles métier sont testables sans serveur ; `main.py` ne fait que les routes. |
| **Cache pour l'API Recherche d'entreprises** | Si elle ne répond pas (réseau, limite d'appels), on lit la dernière réponse enregistrée (`data/sirene_cache/`). Le champ `source_donnees` dit `api` ou `cache`. Les tests passent aussi hors ligne. |
| **Saisie tolérante** | `8429 52 10` ou `84295210`, `01.13Z` ou `0113Z`, `03/11/2026` ou `2026-11-03`, SIREN ou SIRET. |
| **Équivalence NAF 2008 / 2025** | Une entreprise qui donne encore 23.61Z en 2027 reste exonérée par la colonne 23.61Y de la CP/26-599. |

## Cas de test

`tests/test_cas.py` reprend les 8 lignes du sujet, auxquelles s'ajoutent :
- une cellule NAF fusionnée ;
- le passage NAF 2025 ;
- une date avant l'entrée en vigueur ;
- une simulation sur plusieurs lignes ;
- le tarif modifié par la CP/26-606 ;
- des saisies invalides ;
- le parcours du site ;
- le bonus historique (6 tests).

Résultats : `docs/resultats_tests.txt`.

| # | Entrée | Attendu | Obtenu |
|---|---|---|---|
| 1 | 23.61Z, 8429 52 10, 180 000 €, 03/11/2026 | Exonéré, 12 600 € | Exonéré, 12 600 € (CP/26-599) |
| 2a | 01.13Z, 3920 10 24, 20 000 € | Exonéré, 4 000 € | Exonéré, 4 000 € (AP/25-15) |
| 2b | 23.61Z, 3920 10 24 | Non exonéré | Non exonéré |
| 3a | 23.63Z, 2505 90 00, 50 000 €, 01/03/2026 | Partiel, 4 000 € | Partiel, 4 000 € (CP/25-270, 2 %) |
| 3b | 23.63Z, 2505 90 00, 03/11/2026 | Non exonéré | Non exonéré (expirée le 30/04/2026) |
| 4a | Santé, 9018 12 00, 300 000 € | Exonéré, 21 000 € | Exonéré, 21 000 € (CP/25-456 prorogée) |
| 4b | Santé, 9018 12 00, 15/02/2027 | Non exonéré | Non exonéré (expirée le 31/01/2027) |
| 5 | SIREN 983 502 774 | Active en Guadeloupe, non éligible | idem |

Pour tester le site avec de vraies entreprises éligibles : 522 754 852 (BETON PLUS, 23.61Z), 319 982 773 (SGB, 23.63Z), 269 710 877 (CH de Basse-Terre, 86.10Z).

## Limites

- **Le tarif 2026 n'est pas fourni.** La CP/26-606 est appliquée par-dessus le tarif 2024 à partir du 01/11/2026. Pour les 60 codes NC absents du tarif 2024, on ne calcule pas d'économie.
- **Les lignes EX.** On retient le taux normal et on signale qu'un sous-cas dérogatoire existe.
- **Les établissements de santé** sont reconnus par leur code NAF 86.xx. C'est à confirmer auprès de la Région.
