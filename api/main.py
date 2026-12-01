"""Kaz Octroi : API des exonérations d'octroi de mer (Guadeloupe).

Lancement :  uvicorn api.main:app --reload
Documentation interactive : http://127.0.0.1:8000/docs  (OpenAPI : /openapi.json)
"""
from typing import List, Optional

from pathlib import Path as Chemin

from fastapi import FastAPI, HTTPException, Path, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from api import service, sirene

app = FastAPI(
    title="Kaz Octroi : API des exonérations d'octroi de mer",
    version="1.0.0",
    description=("Prototype M2 MIAGE. À partir des délibérations de la Région Guadeloupe et du tarif d'octroi de mer "
                 "2024, indique si une entreprise est éligible, si un bien est exonéré et combien l'entreprise "
                 "perd sans dossier.\n\n**" + service.AVERTISSEMENT + "**"),
    openapi_tags=[{"name": "Entreprise"}, {"name": "Exonération"}, {"name": "Simulation"}, {"name": "Historique"}, {"name": "Référentiel"}],
)
# l'application mobile (Cordova) appelle l'API depuis une autre origine : on l'autorise en lecture
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
con = service.connexion()
IHM = Chemin(__file__).resolve().parent.parent / "ihm"


# --------------------------------------------------------------------------- modèles

class Deliberation(BaseModel):
    deliberation: str = Field(examples=["CP/26-599"])
    objet: Optional[str] = None
    nature: str
    taux_applique: float = Field(description="Taux d'OME appliqué par la délibération (%)")
    designation: Optional[str] = None
    beneficiaire: str = Field(description="Code NAF ou catégorie visé par la ligne")
    date_debut: Optional[str] = None
    date_fin: Optional[str] = Field(None, description="Date de fin effective (prorogations comprises)")
    date_fin_initiale: Optional[str] = None
    prorogee_par: Optional[str] = None


class VarianteTarif(BaseModel):
    code_taric: str
    ex: bool
    libelle: Optional[str] = None
    taux_ome: Optional[float] = None
    source: str


class Recherche(BaseModel):
    code_nc: str
    designation: Optional[str] = None
    beneficiaire: str
    date_importation: str
    statut: str = Field(description="EXONERE, EXONERATION_PARTIELLE ou NON_EXONERE")
    exonere: bool
    taux_ome: Optional[float] = Field(None, description="Taux OME normal du tarif (%)")
    taux_omr: Optional[float] = Field(None, description="Taux OMR, dû dans tous les cas (%)")
    source_tarif: Optional[str] = None
    taux_applique: Optional[float] = Field(None, description="Taux OME après exonération (%)")
    date_fin: Optional[str] = None
    deliberations_applicables: List[Deliberation]
    explication: List[str] = Field(description="Pourquoi une délibération s'applique, ou pourquoi aucune")
    variantes_tarif: List[VarianteTarif]
    alertes: List[str]
    avertissement: str


class LigneSimulation(BaseModel):
    code_nc: str = Field(examples=["8429 52 10"])
    valeur_caf: float = Field(ge=0, description="Valeur CAF annuelle importée (€)", examples=[180000])


class DemandeSimulation(BaseModel):
    naf: Optional[str] = Field(None, examples=["23.61Z"])
    categorie: Optional[str] = Field(None, description="Si le bénéficiaire n'a pas de code NAF (ex. ETAB_SANTE)")
    date_importation: str = Field(examples=["2026-11-03"])
    lignes: List[LigneSimulation] = Field(min_length=1)


class DetailSimulation(BaseModel):
    code_nc: str
    designation: Optional[str] = None
    valeur_caf: float
    statut: str
    deliberation: Optional[str] = None
    taux_ome: Optional[float] = None
    taux_applique: Optional[float] = None
    taux_omr: Optional[float] = None
    om_sans_dossier: Optional[float] = None
    om_avec_dossier: Optional[float] = None
    economie: Optional[float] = None
    explication: List[str]


class Simulation(BaseModel):
    beneficiaire: str
    date_importation: str
    om_sans_dossier: float = Field(description="OME + OMR dus sans dossier (€)")
    om_avec_dossier: float = Field(description="OME réduit + OMR dus avec dossier (€)")
    manque_a_gagner: float = Field(description="Économie perdue si l'entreprise ne monte pas de dossier (€/an)")
    complet: bool = Field(description="Faux si une ligne n'a pas pu être chiffrée")
    resume: str
    lignes: List[DetailSimulation]
    avertissement: str


class Eligibilite(BaseModel):
    siren: str
    raison_sociale: Optional[str] = None
    naf: Optional[str] = None
    naf_2025: Optional[str] = None
    entreprise_active: bool
    etablissement_guadeloupe: bool
    codes_postaux: List[str]
    activite_eligible: bool
    categories_possibles: List[str]
    eligible: bool
    nb_biens_exonerables: int
    explication: List[str]
    source_donnees: str = Field(description="'api' (temps réel) ou 'cache' (API indisponible)")
    avertissement: str


def _erreur(e):
    raise HTTPException(status_code=422, detail=str(e))


# --------------------------------------------------------------------------- routes

@app.get("/entreprises/{siren}/eligibilite", response_model=Eligibilite, tags=["Entreprise"],
         summary="Éligibilité d'une entreprise",
         responses={404: {"description": "SIREN introuvable"}, 422: {"description": "SIREN invalide"}})
def eligibilite(siren: str = Path(description="SIREN (9 chiffres, espaces acceptés)", examples=["983502774"]),
                date: Optional[str] = Query(None, description="Date de référence (défaut : aujourd'hui)")):
    """Interroge l'API Recherche d'entreprises : raison sociale, NAF, entreprise active, établissement en
    Guadeloupe, puis vérifie si l'activité figure parmi les activités agréées par la Région."""
    try:
        e, source = sirene.chercher(siren)
        return {**service.eligibilite(con, e, date), "source_donnees": source}
    except sirene.EntrepriseIntrouvable as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (ValueError, service.ErreurSaisie) as exc:
        _erreur(exc)


@app.get("/entreprises/{siren}/produits", tags=["Entreprise"],
         summary="Produits exonérés pour une entreprise (parcours du site)",
         responses={404: {"description": "SIREN introuvable"}, 422: {"description": "Saisie invalide"}})
def produits(siren: str = Path(description="SIREN (9 chiffres) ou SIRET (14 chiffres)", examples=["983502774"]),
             code_nc: Optional[str] = Query(None, description="Facultatif : ne garder que ce produit"),
             valeur_caf: Optional[float] = Query(None, ge=0, description="Facultatif : valeur CAF annuelle du produit"),
             date: Optional[str] = Query(None, description="Date d'importation (défaut : aujourd'hui)")):
    """Éligibilité de l'entreprise puis, si elle est éligible, la liste des produits exonérés pour son activité :
    libellé, code NC, taux avec exonération, taux normal, délibération. Filtrée sur un code NC s'il est donné.
    Une activité de santé (NAF 86.xx) reçoit la liste des établissements de santé (CP/25-456)."""
    try:
        siren_, _ = service.norm_siren_siret(siren)
        e, source = sirene.chercher(siren_)
        r = service.produits_entreprise(con, e, date, code_nc, valeur_caf)
        r["entreprise"]["source_donnees"] = source
        return r
    except sirene.EntrepriseIntrouvable as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except (ValueError, service.ErreurSaisie) as exc:
        _erreur(exc)


@app.get("/exonerations", response_model=Recherche, tags=["Exonération"], summary="Recherche d'exonération",
         responses={422: {"description": "Paramètre invalide"}})
def recherche(code_nc: str = Query(description="Code NC (8 chiffres, ou 10 pour un code TARIC)", examples=["8429 52 10"]),
              date: str = Query(description="Date d'importation (AAAA-MM-JJ ou JJ/MM/AAAA)", examples=["2026-11-03"]),
              naf: Optional[str] = Query(None, description="Code NAF (01.13Z, 0113Z ou NAF 2025)", examples=["23.61Z"]),
              categorie: Optional[str] = Query(None, description="Catégorie sans NAF, ex. ETAB_SANTE")):
    """Délibérations applicables au bien pour l'activité (ou la catégorie) à la date d'importation, taux appliqué,
    date de fin, et taux OME du tarif. Explique pourquoi aucune délibération ne s'applique le cas échéant."""
    try:
        return service.rechercher(con, code_nc, naf, categorie, date)
    except service.ErreurSaisie as exc:
        _erreur(exc)


@app.post("/simulations", response_model=Simulation, tags=["Simulation"], summary="Simulation du manque à gagner",
          responses={422: {"description": "Paramètre invalide"}})
def simulation(demande: DemandeSimulation):
    """Pour une liste de biens (code NC, valeur CAF annuelle) : OM dû sans dossier, OM dû avec dossier, manque à
    gagner et détail par ligne. Économie = valeur CAF × (taux OME − taux appliqué) / 100 ; l'OMR reste dû."""
    try:
        return service.simuler(con, [l.model_dump() for l in demande.lignes], demande.naf, demande.categorie,
                               demande.date_importation)
    except service.ErreurSaisie as exc:
        _erreur(exc)


@app.get("/deliberations", tags=["Référentiel"], summary="Liste des délibérations et leur période de vigueur")
def deliberations():
    rows = con.execute("""SELECT d.numero, d.nature, d.objet, d.date_seance, d.date_publication, v.date_debut,
                          v.date_fin_initiale, v.date_fin_effective, v.prorogee_par, v.date_abrogation, v.abrogee_par,
                          (SELECT COUNT(*) FROM exoneration l WHERE l.numero = d.numero) AS nb_lignes
                          FROM deliberation d JOIN v_deliberation_vigueur v ON v.numero = d.numero
                          ORDER BY d.date_seance""").fetchall()
    return [dict(r) for r in rows]


@app.get("/deliberations/{numero:path}/historique", tags=["Historique"],
         summary="Historique d'une délibération et statut à une date",
         responses={422: {"description": "Délibération inconnue ou date invalide"}})
def historique_deliberation(numero: str = Path(description="Numéro, ex. CP/25-456", examples=["CP/25-456"]),
                            date: Optional[str] = Query(None, description="Répondre « à telle date » (AAAA-MM-JJ ou JJ/MM/AAAA)",
                                                        examples=["2026-11-03"])):
    """Chronologie d'une délibération : adoption, publication, entrée en vigueur, prorogations, abrogation, fin.
    Avec `date`, dit si elle était en vigueur, expirée, abrogée ou pas encore applicable ce jour-là."""
    try:
        return service.historique_deliberation(con, numero, date)
    except service.ErreurSaisie as exc:
        _erreur(exc)


@app.get("/exonerations/historique", tags=["Historique"], summary="Historique de l'exonération d'un bien",
         responses={422: {"description": "Paramètre invalide"}})
def historique_bien(code_nc: str = Query(examples=["9018 12 00"]),
                    naf: Optional[str] = Query(None, examples=["23.61Z"]),
                    categorie: Optional[str] = Query(None, examples=["ETAB_SANTE"]),
                    date: Optional[str] = Query(None, description="Répondre « à telle date »")):
    """Périodes pendant lesquelles le bien a été exonéré pour ce bénéficiaire (prorogations et abrogations comprises)."""
    try:
        return service.historique_bien(con, code_nc, naf, categorie, date)
    except service.ErreurSaisie as exc:
        _erreur(exc)


@app.get("/categories", tags=["Référentiel"], summary="Catégories de bénéficiaires sans code NAF")
def categories():
    return [dict(r) for r in con.execute("SELECT * FROM categorie_beneficiaire")]


@app.get("/favicon.svg", include_in_schema=False)
@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return FileResponse(IHM / "favicon.svg", media_type="image/svg+xml")


ICONES = {"icon-192.png", "icon-512.png", "icon-maskable-512.png", "apple-touch-icon.png", "app.ico"}


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(IHM / "manifest.webmanifest", media_type="application/manifest+json")


@app.get("/sw.js", include_in_schema=False)
def service_worker():
    return FileResponse(IHM / "sw.js", media_type="application/javascript", headers={"Cache-Control": "no-cache"})


PHOTOS = {"president.jpg", "president.png"}


@app.get("/img/{nom}", include_in_schema=False)
def photo(nom: str):
    if nom not in PHOTOS or not (IHM / "img" / nom).is_file():
        raise HTTPException(status_code=404)
    return FileResponse(IHM / "img" / nom)


@app.get("/icons/{nom}", include_in_schema=False)
def icone(nom: str):
    if nom not in ICONES:
        raise HTTPException(status_code=404)
    return FileResponse(IHM / "icons" / nom)


@app.get("/", include_in_schema=False)
def accueil():
    """Interface web (dossier ihm/)."""
    return FileResponse(IHM / "index.html")
