"""Cas de test du sujet (tarif 2024) + cas complémentaires.  Lancer : pytest -v"""
import os

os.environ.setdefault("SIRENE_OFFLINE", "1")          # tests reproductibles : SIREN lu dans le cache

import pytest
from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def simule(naf=None, categorie=None, nc=None, caf=None, date=None):
    body = {"date_importation": date, "lignes": [{"code_nc": nc, "valeur_caf": caf}]}
    body.update({"naf": naf} if naf else {"categorie": categorie})
    r = client.post("/simulations", json=body)
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ les 8 lignes du sujet

CAS = [
    # id,  naf,      categorie,    nc,           caf,     date,         statut,                   économie, délibération
    ("1",  "23.61Z", None,         "8429 52 10", 180000, "03/11/2026", "EXONERE",               12600,  "CP/26-599"),
    ("2a", "01.13Z", None,         "3920 10 24", 20000,  "03/11/2026", "EXONERE",               4000,   "AP/25-15"),
    ("2b", "23.61Z", None,         "3920 10 24", 20000,  "03/11/2026", "NON_EXONERE",           0,      None),
    ("3a", "23.63Z", None,         "2505 90 00", 50000,  "01/03/2026", "EXONERATION_PARTIELLE", 4000,   "CP/25-270"),
    ("3b", "23.63Z", None,         "2505 90 00", 50000,  "03/11/2026", "NON_EXONERE",           0,      None),
    ("4a", None,     "ETAB_SANTE", "9018 12 00", 300000, "03/11/2026", "EXONERE",               21000,  "CP/25-456"),
    ("4b", None,     "ETAB_SANTE", "9018 12 00", 300000, "15/02/2027", "NON_EXONERE",           0,      None),
]


@pytest.mark.parametrize("cas,naf,cat,nc,caf,date,statut,eco,delib", CAS, ids=[c[0] for c in CAS])
def test_cas_sujet(cas, naf, cat, nc, caf, date, statut, eco, delib):
    s = simule(naf, cat, nc, caf, date)
    ligne = s["lignes"][0]
    assert ligne["statut"] == statut
    assert ligne["economie"] == eco
    assert s["manque_a_gagner"] == eco
    assert ligne["deliberation"] == delib
    assert ligne["explication"], "l'API doit dire pourquoi"


def test_cas_5_siren_non_eligible():
    r = client.get("/entreprises/983 502 774/eligibilite").json()
    assert r["entreprise_active"] is True
    assert r["etablissement_guadeloupe"] is True
    assert r["activite_eligible"] is False
    assert r["eligible"] is False
    assert r["naf"] == "62.02A"


# ------------------------------------------------------------------ explications attendues

def test_2b_dit_pourquoi():
    r = client.get("/exonerations", params={"code_nc": "39201024", "naf": "23.61Z", "date": "2026-11-03"}).json()
    assert "pour l'activité 23.61Z" in r["explication"][0]


def test_3b_expiree():
    r = client.get("/exonerations", params={"code_nc": "2505 90 00", "naf": "2363Z", "date": "2026-11-03"}).json()
    assert any("CP/25-270" in e and "expiré le 30/04/2026" in e for e in r["explication"])


def test_4a_prorogation_prise_en_compte():
    r = client.get("/exonerations", params={"code_nc": "90181200", "categorie": "ETAB_SANTE", "date": "2026-11-03"}).json()
    d = r["deliberations_applicables"][0]
    assert d["date_fin_initiale"] == "2026-07-31" and d["date_fin"] == "2027-01-31"
    assert d["prorogee_par"] == "CP/26-220"


def test_4b_expiree_apres_prorogation():
    r = client.get("/exonerations", params={"code_nc": "90181200", "categorie": "ETAB_SANTE", "date": "2027-02-15"}).json()
    assert any("31/01/2027" in e and "CP/26-220" in e for e in r["explication"])


# ------------------------------------------------------------------ cas supplémentaires (cas inconnu de soutenance)

def test_cellule_fusionnee_cp_26_465():
    """8467 89 00 : NAF 25.12Z écrit une seule fois pour plusieurs biens."""
    r = client.get("/exonerations", params={"code_nc": "8467 89 00", "naf": "25.12Z", "date": "2026-11-03"}).json()
    assert r["exonere"] and r["deliberations_applicables"][0]["deliberation"] == "CP/26-465"


def test_naf_2025_apres_2027():
    """Après le 1/1/2027 la CP/26-599 vise 23.61Y ; une entreprise qui donne encore 23.61Z doit rester exonérée."""
    for naf in ("23.61Z", "23.61Y"):
        r = client.get("/exonerations", params={"code_nc": "84295210", "naf": naf, "date": "2027-03-01"}).json()
        assert r["exonere"], naf


def test_avant_entree_en_vigueur():
    r = client.get("/exonerations", params={"code_nc": "84295210", "naf": "23.61Z", "date": "2026-10-01"}).json()
    assert not r["exonere"]
    assert any("n'entre en vigueur que le 26/10/2026" in e for e in r["explication"])


def test_simulation_multi_lignes():
    body = {"naf": "01.13Z", "date_importation": "2026-11-03",
            "lignes": [{"code_nc": "3920 10 24", "valeur_caf": 20000}, {"code_nc": "8429 52 10", "valeur_caf": 100000}]}
    s = client.post("/simulations", json=body).json()
    assert s["manque_a_gagner"] == 4000
    assert s["om_sans_dossier"] == 20000 * 0.225 + 100000 * 0.095
    assert s["om_avec_dossier"] == 20000 * 0.025 + 100000 * 0.095


def test_tarif_modifie_par_cp_26_606():
    r = client.get("/exonerations", params={"code_nc": "7604 10 10", "naf": "24.42Z", "date": "2026-11-15"}).json()
    assert r["source_tarif"] == "CP/26-606"
    assert any(v["ex"] and v["taux_ome"] == 0 for v in r["variantes_tarif"])


def test_entrees_invalides():
    assert client.get("/exonerations", params={"code_nc": "12", "naf": "23.61Z", "date": "2026-11-03"}).status_code == 422
    assert client.get("/exonerations", params={"code_nc": "84295210", "date": "2026-11-03"}).status_code == 422
    assert client.get("/exonerations", params={"code_nc": "84295210", "naf": "x", "date": "demain"}).status_code == 422
    assert client.get("/entreprises/123/eligibilite").status_code == 422


def test_page_accueil():
    r = client.get("/")
    assert r.status_code == 200 and "Vérifier mon éligibilité" in r.text


# ------------------------------------------------------------------ parcours du site : SIREN -> produits exonérés

FAUX = {  # entreprises fictives, uniquement pour les tests (l'API SIRENE est remplacée)
    "111111111": {"siren": "111111111", "nom_complet": "BETON TEST", "activite_principale": "23.61Z",
                  "activite_principale_naf25": "23.61Y", "etat_administratif": "A",
                  "siege": {"code_postal": "97122", "etat_administratif": "A"}, "matching_etablissements": []},
    "222222222": {"siren": "222222222", "nom_complet": "CLINIQUE TEST", "activite_principale": "86.10Z",
                  "activite_principale_naf25": "86.10Z", "etat_administratif": "A",
                  "siege": {"code_postal": "97110", "etat_administratif": "A"}, "matching_etablissements": []},
}


@pytest.fixture
def sirene_fictif(monkeypatch):
    from api import sirene
    vrai = sirene.chercher
    monkeypatch.setattr(sirene, "chercher", lambda s: (FAUX[s], "test") if s in FAUX else vrai(s))


def test_produits_non_eligible_on_s_arrete():
    r = client.get("/entreprises/983502774/produits").json()
    assert r["entreprise"]["eligible"] is False and r["produits"] == [] and r["message"]


def test_produits_liste_par_siret(sirene_fictif):
    r = client.get("/entreprises/11111111100012/produits", params={"date": "2026-11-03"}).json()
    assert r["entreprise"]["eligible"]
    ncs = [p["code_nc"] for p in r["produits"]]
    assert "8429 52 10" in ncs and len(ncs) == len(set(ncs))
    assert {d["numero"] for d in r["deliberations"]} == {"AP/25-15", "CP/26-599"}


def test_produits_filtre_nc_et_caf(sirene_fictif):
    r = client.get("/entreprises/111111111/produits",
                   params={"date": "2026-11-03", "code_nc": "8429 52 10", "valeur_caf": 180000}).json()
    assert len(r["produits"]) == 1 and r["produits"][0]["economie"] == 12600


def test_produits_nc_non_exonere(sirene_fictif):
    r = client.get("/entreprises/111111111/produits", params={"date": "2026-11-03", "code_nc": "39201024"}).json()
    assert r["produits"] == [] and "pas exonéré" in r["message"]


def test_produits_sante_par_naf(sirene_fictif):
    r = client.get("/entreprises/222222222/produits", params={"date": "2026-11-03"}).json()
    assert r["entreprise"]["eligible"] and len(r["produits"]) == 28
    assert r["deliberations"][0]["prorogee_par"] == "CP/26-220"


def test_favicon():
    assert client.get("/favicon.svg").status_code == 200


# ------------------------------------------------------------------ bonus équipe 3 : historique

def test_historique_prorogation_a_la_date():
    r = client.get("/deliberations/CP/25-456/historique", params={"date": "2026-11-03"}).json()
    assert r["a_la_date"]["statut"] == "EN_VIGUEUR"
    assert "CP/26-220" in r["a_la_date"]["phrase"] and "31/07/2026" in r["a_la_date"]["sans_prorogation"]
    types = [e["type"] for e in r["evenements"]]
    assert types.index("PROROGATION") < types.index("FIN_INITIALE") < types.index("FIN_EFFECTIVE")


def test_historique_expiree_apres_prorogation():
    r = client.get("/deliberations/CP/25-456/historique", params={"date": "15/02/2027"}).json()
    assert r["a_la_date"]["statut"] == "EXPIREE"


def test_historique_abrogation_annexe_1():
    r = client.get("/deliberations/AP/23-30/historique", params={"date": "2025-09-01"}).json()
    assert r["a_la_date"]["statut"] == "ABROGEE" and r["abrogee_par"] == "AP/25-15"
    assert r["texte_disponible"] is False
    ap = client.get("/deliberations/AP/25-15/historique").json()
    assert sum(1 for e in ap["evenements"] if e["type"] == "ABROGATION_EMISE") == 7


def test_historique_pas_encore():
    r = client.get("/deliberations/CP/26-599/historique", params={"date": "2026-10-01"}).json()
    assert r["a_la_date"]["statut"] == "PAS_ENCORE"


def test_historique_bien_periodes():
    r = client.get("/exonerations/historique", params={"code_nc": "90181200", "categorie": "ETAB_SANTE"}).json()
    p = r["periodes"][0]
    assert (p["deliberation"], p["date_debut"], p["date_fin"]) == ("CP/25-456", "2025-07-31", "2027-01-31")


def test_historique_inconnue():
    assert client.get("/deliberations/CP/99-999/historique").status_code == 422


# ------------------------------------------------------------------ application (PWA)

def test_pwa_fichiers():
    m = client.get("/manifest.webmanifest")
    assert m.status_code == 200 and m.json()["display"] == "standalone"
    assert client.get("/sw.js").headers["content-type"].startswith("application/javascript")
    for icone in m.json()["icons"]:
        assert client.get(icone["src"]).status_code == 200
    assert client.get("/icons/../api/main.py").status_code == 404
