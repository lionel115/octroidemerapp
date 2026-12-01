"""Règles métier : recherche d'exonération, simulation, éligibilité."""
import datetime as dt
import re
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data" / "octroi.db"

AVERTISSEMENT = ("Estimation indicative. L'exonération n'est acquise qu'après dépôt d'un dossier auprès de la "
                 "Région AVANT le dédouanement, puis présentation de l'attestation d'exonération en douane. "
                 "L'octroi de mer régional (OMR) reste dû dans tous les cas.")

# Codes postaux en 971 qui ne relèvent pas de la Région Guadeloupe (collectivités distinctes)
HORS_REGION = {"97133": "Saint-Barthélemy", "97150": "Saint-Martin"}

# NAF du secteur santé : indication seulement (la CP/25-456 définit le bénéficiaire sans code NAF)
NAF_SANTE = re.compile(r"^86\.(10|21|22|23|90)")

# Requête unique demandée par le sujet : activité X, bien Y, date D -> délibérations et taux
SQL_APPLICABLES = """
SELECT l.numero, d.objet, d.nature, l.taux_applique, l.designation,
       v.date_debut, v.date_fin_initiale, v.date_fin_effective, v.prorogee_par,
       l.date_debut_ligne, l.date_fin_ligne, b.code_naf, b.categorie
FROM exoneration l
JOIN beneficiaire b           ON b.id = l.beneficiaire_id
JOIN deliberation d           ON d.numero = l.numero
JOIN v_deliberation_vigueur v ON v.numero = l.numero
WHERE l.code_nc = :nc
  AND (b.code_naf IN (SELECT equivalent FROM v_naf_equivalent WHERE code = :naf) OR b.categorie = :cat)
  AND :date >= v.date_debut
  AND (v.date_fin_effective IS NULL OR :date <= v.date_fin_effective)
  AND (v.date_abrogation   IS NULL OR :date <  v.date_abrogation)
  AND (l.date_debut_ligne  IS NULL OR :date >= l.date_debut_ligne)
  AND (l.date_fin_ligne    IS NULL OR :date <= l.date_fin_ligne)
ORDER BY l.taux_applique, v.date_fin_effective DESC
"""

# Même chose sans filtre de date : sert à expliquer POURQUOI rien ne s'applique
SQL_CANDIDATES = """
SELECT l.numero, l.taux_applique, v.date_debut, v.date_fin_effective, v.prorogee_par,
       v.date_abrogation, v.abrogee_par, l.date_debut_ligne, l.date_fin_ligne, b.code_naf, b.categorie
FROM exoneration l
JOIN beneficiaire b           ON b.id = l.beneficiaire_id
JOIN v_deliberation_vigueur v ON v.numero = l.numero
WHERE l.code_nc = :nc
  AND (b.code_naf IN (SELECT equivalent FROM v_naf_equivalent WHERE code = :naf) OR b.categorie = :cat)
"""


class ErreurSaisie(ValueError):
    pass


def connexion():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


# --------------------------------------------------------------------------- normalisation des entrées

def norm_nc(txt):
    s = re.sub(r"[\s.]", "", str(txt or ""))
    if not re.fullmatch(r"\d{8}(\d{2})?", s):
        raise ErreurSaisie(f"Code NC invalide : {txt!r} (8 chiffres attendus, ex. 8429 52 10)")
    return s[:8], s[8:]


def norm_naf(txt):
    if txt is None:
        return None
    s = re.sub(r"[\s.]", "", str(txt)).upper()
    m = re.fullmatch(r"(\d{2})(\d{2})([A-Z])", s)
    if not m:
        raise ErreurSaisie(f"Code NAF invalide : {txt!r} (ex. 23.61Z)")
    return f"{m.group(1)}.{m.group(2)}{m.group(3)}"


def norm_date(txt):
    if isinstance(txt, dt.date):
        return txt.isoformat()
    s = str(txt or "").strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return dt.datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            pass
    raise ErreurSaisie(f"Date d'importation invalide : {txt!r} (AAAA-MM-JJ ou JJ/MM/AAAA)")


def fmt_date(iso):
    return dt.date.fromisoformat(iso).strftime("%d/%m/%Y") if iso else None


def fmt_nc(nc):
    return f"{nc[:4]} {nc[4:6]} {nc[6:8]}"


def euros(x):
    return f"{x:,.2f} €".replace(",", " ").replace(".", ",")


def beneficiaire(con, naf, categorie):
    if bool(naf) == bool(categorie):
        raise ErreurSaisie("Indiquer soit un code NAF, soit une catégorie de bénéficiaire (ex. ETAB_SANTE)")
    if categorie:
        cat = categorie.upper()
        if not con.execute("SELECT 1 FROM categorie_beneficiaire WHERE code=?", (cat,)).fetchone():
            codes = [r[0] for r in con.execute("SELECT code FROM categorie_beneficiaire")]
            raise ErreurSaisie(f"Catégorie inconnue : {categorie!r} (valeurs possibles : {', '.join(codes)})")
        return None, cat
    return norm_naf(naf), None


# --------------------------------------------------------------------------- tarif

def tarif(con, nc, complement, date):
    """Taux OME normal du bien : dernière publication en vigueur à la date (tarif 2024 + modifications)."""
    rows = con.execute("""
        SELECT t.*, s.date_effet FROM taux t JOIN source_tarif s ON s.code = t.source
        WHERE t.code_nc = ? AND s.date_effet <= ? ORDER BY s.date_effet DESC, t.id""", (nc, date)).fetchall()
    if not rows:
        return None
    derniere = rows[0]["source"]
    rows = [r for r in rows if r["source"] == derniere] + [r for r in rows if r["source"] != derniere]
    vus, uniques = set(), []
    for r in rows:                                    # la source la plus récente l'emporte
        k = (r["complement"], r["ex"], r["libelle"] if r["ex"] else "")
        if k not in vus:
            vus.add(k)
            uniques.append(r)
    base = [r for r in uniques if not r["ex"] and r["complement"] == complement]
    variantes = [dict(code_taric=fmt_nc(r["code_nc"]) + (f" {r['complement']}" if r["complement"] else ""),
                      ex=bool(r["ex"]), libelle=r["libelle"], taux_ome=r["ome"], source=r["source"])
                 for r in uniques if r["ex"] or r["complement"] != complement]
    if not base:
        return dict(taux_ome=None, taux_omr=None, libelle=None, source=None, variantes=variantes)
    b = base[0]
    return dict(taux_ome=b["ome"], taux_omr=b["omre"] if b["omre"] is not None else 2.5, libelle=b["libelle"],
                source=b["source"], variantes=variantes)


# --------------------------------------------------------------------------- recherche

def _pourquoi_pas(con, nc, naf, cat, date):
    """Explique l'absence de délibération applicable."""
    raisons = []
    cand = con.execute(SQL_CANDIDATES, dict(nc=nc, naf=naf, cat=cat)).fetchall()
    for c in cand:
        n = c["numero"]
        if c["date_abrogation"] and date >= c["date_abrogation"]:
            raisons.append(f"{n} prévoit ce bien mais a été abrogée par {c['abrogee_par']} le {fmt_date(c['date_abrogation'])}.")
        elif date < (c["date_debut"] or "0"):
            raisons.append(f"{n} prévoit ce bien mais n'entre en vigueur que le {fmt_date(c['date_debut'])}.")
        elif c["date_fin_effective"] and date > c["date_fin_effective"]:
            pro = f" (après prorogation par {c['prorogee_par']})" if c["prorogee_par"] else ""
            raisons.append(f"{n} prévoit ce bien mais a expiré le {fmt_date(c['date_fin_effective'])}{pro}.")
        elif c["date_fin_ligne"] and date > c["date_fin_ligne"]:
            raisons.append(f"{n} vise le code {c['code_naf']} seulement jusqu'au {fmt_date(c['date_fin_ligne'])} "
                           f"(passage à la NAF 2025).")
        elif c["date_debut_ligne"] and date < c["date_debut_ligne"]:
            continue                                  # colonne NAF 2025 pas encore active : sans intérêt
    if not cand:
        qui = f"l'activité {naf}" if naf else f"la catégorie {cat}"
        autres = con.execute("""SELECT DISTINCT COALESCE(b.code_naf, b.categorie) FROM exoneration l
                                JOIN beneficiaire b ON b.id = l.beneficiaire_id WHERE l.code_nc = ?""", (nc,)).fetchall()
        if autres:
            liste = ", ".join(sorted(a[0] for a in autres)[:8])
            raisons.append(f"Aucune délibération n'exonère le bien {fmt_nc(nc)} pour {qui}. Il est exonéré pour "
                           f"{len(autres)} autre(s) bénéficiaire(s) : {liste}{', …' if len(autres) > 8 else '.'}")
        else:
            raisons.append(f"Le bien {fmt_nc(nc)} ne figure dans aucune délibération d'exonération.")
        if naf and not con.execute("SELECT 1 FROM agrement a JOIN v_naf_equivalent e ON e.equivalent = a.code_naf "
                                   "WHERE e.code = ?", (naf,)).fetchone():
            raisons.append(f"L'activité {naf} ne figure pas dans la liste des activités agréées (annexe II d'AP/25-15).")
    return raisons or ["Aucune délibération en vigueur à cette date."]


def rechercher(con, code_nc, naf=None, categorie=None, date=None):
    nc, complement = norm_nc(code_nc)
    naf, cat = beneficiaire(con, naf, categorie)
    d = norm_date(date)
    rows = con.execute(SQL_APPLICABLES, dict(nc=nc, naf=naf, cat=cat, date=d)).fetchall()
    t = tarif(con, nc, complement, d)
    applicables = [dict(
        deliberation=r["numero"], objet=r["objet"], nature=r["nature"], taux_applique=r["taux_applique"],
        designation=r["designation"], beneficiaire=r["code_naf"] or r["categorie"],
        date_debut=r["date_debut"], date_fin=r["date_fin_effective"], date_fin_initiale=r["date_fin_initiale"],
        prorogee_par=r["prorogee_par"]) for r in rows]
    alertes = []
    if t is None:
        alertes.append(f"Code NC {fmt_nc(nc)} absent du tarif : taux OME inconnu, économie non calculable.")
    elif t["taux_ome"] is None:
        alertes.append(f"Le code {fmt_nc(nc)} est subdivisé dans le tarif (codes TARIC / EX) : "
                       "préciser le code à 10 chiffres pour obtenir le taux.")
    elif t["variantes"]:
        alertes.append("Le tarif prévoit des sous-cas dérogatoires (EX) ou des codes TARIC pour ce bien : "
                       "le taux normal est retenu, vérifier si un sous-cas s'applique.")
    for a in applicables:
        if a["beneficiaire"] and naf and a["beneficiaire"] != naf:
            alertes.append(f"{a['deliberation']} vise le code {a['beneficiaire']}, équivalent de {naf} "
                           "(passage NAF 2008 / NAF 2025).")
    meilleure = applicables[0] if applicables else None
    if meilleure:
        a = meilleure
        pro = f", prorogée par {a['prorogee_par']}" if a["prorogee_par"] else ""
        fin = f"jusqu'au {fmt_date(a['date_fin'])}{pro}" if a["date_fin"] else "sans date de fin"
        explication = (f"{a['deliberation']} exonère ce bien pour {a['beneficiaire']} au taux de "
                       f"{a['taux_applique']:g} % (au lieu de {t['taux_ome']:g} % au tarif), en vigueur du "
                       f"{fmt_date(a['date_debut'])} {fin}.") if t and t["taux_ome"] is not None else \
                      f"{a['deliberation']} exonère ce bien pour {a['beneficiaire']} au taux de {a['taux_applique']:g} %."
        raisons = [explication]
        if t and t["taux_ome"] is not None and t["taux_ome"] <= a["taux_applique"]:
            raisons.append("Le taux OME du tarif n'est pas supérieur au taux de la délibération : aucune économie.")
    else:
        raisons = _pourquoi_pas(con, nc, naf, cat, d)
    statut = "NON_EXONERE"
    if meilleure:
        statut = "EXONERATION_PARTIELLE" if meilleure["taux_applique"] > 0 else "EXONERE"
    return dict(code_nc=fmt_nc(nc) + (f" {complement}" if complement else ""), designation=t["libelle"] if t else None,
                beneficiaire=naf or cat, date_importation=d, statut=statut, exonere=bool(meilleure),
                taux_ome=t["taux_ome"] if t else None, taux_omr=t["taux_omr"] if t else None,
                source_tarif=t["source"] if t else None,
                taux_applique=meilleure["taux_applique"] if meilleure else (t["taux_ome"] if t else None),
                date_fin=meilleure["date_fin"] if meilleure else None,
                deliberations_applicables=applicables, explication=raisons,
                variantes_tarif=t["variantes"] if t else [], alertes=alertes, avertissement=AVERTISSEMENT)


# --------------------------------------------------------------------------- simulation

def simuler(con, lignes, naf=None, categorie=None, date=None):
    if not lignes:
        raise ErreurSaisie("La liste des lignes est vide")
    detail, sans, avec, ok = [], 0.0, 0.0, True
    for i, l in enumerate(lignes, 1):
        caf = float(l["valeur_caf"])
        if caf < 0:
            raise ErreurSaisie(f"Ligne {i} : valeur CAF négative")
        r = rechercher(con, l["code_nc"], naf, categorie, date)
        ome, omr = r["taux_ome"], r["taux_omr"] or 0
        if ome is None:
            ok = False
            detail.append(dict(code_nc=r["code_nc"], designation=r["designation"], valeur_caf=caf, statut=r["statut"],
                               deliberation=None, taux_ome=None, taux_applique=None, taux_omr=None,
                               om_sans_dossier=None, om_avec_dossier=None, economie=None,
                               explication=r["explication"] + r["alertes"]))
            continue
        applique = min(r["taux_applique"], ome) if r["exonere"] else ome
        dette_sans = round(caf * (ome + omr) / 100, 2)
        dette_avec = round(caf * (applique + omr) / 100, 2)
        eco = round(caf * (ome - applique) / 100, 2)
        sans += dette_sans
        avec += dette_avec
        detail.append(dict(code_nc=r["code_nc"], designation=r["designation"], valeur_caf=caf, statut=r["statut"],
                           deliberation=r["deliberations_applicables"][0]["deliberation"] if r["exonere"] else None,
                           taux_ome=ome, taux_applique=applique, taux_omr=omr, om_sans_dossier=dette_sans,
                           om_avec_dossier=dette_avec, economie=eco, explication=r["explication"] + r["alertes"]))
    manque = round(sans - avec, 2)
    return dict(beneficiaire=norm_naf(naf) if naf else categorie.upper(), date_importation=norm_date(date),
                om_sans_dossier=round(sans, 2), om_avec_dossier=round(avec, 2), manque_a_gagner=manque,
                complet=ok, resume=f"Sans dossier d'exonération, l'entreprise paierait {euros(sans)} d'octroi de mer ; "
                f"avec dossier, {euros(avec)}. Manque à gagner : {euros(manque)} par an."
                + ("" if ok else " (certaines lignes n'ont pas pu être chiffrées)"),
                lignes=detail, avertissement=AVERTISSEMENT)


# --------------------------------------------------------------------------- éligibilité

def eligibilite(con, entreprise, date=None):
    """entreprise : un résultat de l'API Recherche d'entreprises."""
    d = norm_date(date or dt.date.today())
    naf = norm_naf(entreprise.get("activite_principale")) if entreprise.get("activite_principale") else None
    naf25 = entreprise.get("activite_principale_naf25")
    active = entreprise.get("etat_administratif") == "A"

    etabs = [e for e in (entreprise.get("matching_etablissements") or []) if e.get("code_postal")]
    if not etabs and entreprise.get("siege"):
        etabs = [entreprise["siege"]]
    gpe = [e for e in etabs if str(e.get("code_postal", "")).startswith("971")
           and e["code_postal"] not in HORS_REGION and e.get("etat_administratif", "A") == "A"]
    cps = sorted({e["code_postal"] for e in etabs})

    raisons = []
    if active and gpe:
        raisons.append(f"Entreprise active, établissement actif en Guadeloupe ({', '.join(sorted({e['code_postal'] for e in gpe}))}).")
    agrees = [r["numero"] for r in con.execute(
        "SELECT DISTINCT a.numero FROM agrement a JOIN v_naf_equivalent e ON e.equivalent = a.code_naf "
        "WHERE e.code IN (?, ?)", (naf, naf25))]
    nb_biens = con.execute(f"""SELECT COUNT(DISTINCT l.code_nc) FROM exoneration l
        JOIN beneficiaire b ON b.id = l.beneficiaire_id JOIN v_deliberation_vigueur v ON v.numero = l.numero
        WHERE b.code_naf IN (SELECT equivalent FROM v_naf_equivalent WHERE code IN (:a, :b))
          AND :d >= v.date_debut AND (v.date_fin_effective IS NULL OR :d <= v.date_fin_effective)
          AND (v.date_abrogation IS NULL OR :d < v.date_abrogation)""", dict(a=naf, b=naf25, d=d)).fetchone()[0]
    eligible_naf = bool(agrees) or nb_biens > 0
    if agrees:
        raisons.append(f"L'activité {naf} figure parmi les activités agréées ({', '.join(agrees)}, annexe II).")
    elif nb_biens:
        raisons.append(f"L'activité {naf} est visée par une délibération sectorielle en vigueur.")
    else:
        raisons.append(f"L'activité {naf} ({naf25 or 'NAF 2025 inconnue'}) ne figure pas parmi les activités "
                       "agréées par la Région (annexe II d'AP/25-15) ni dans une délibération sectorielle en vigueur.")
    if nb_biens:
        raisons.append(f"{nb_biens} code(s) NC exonérable(s) pour cette activité au {fmt_date(d)}.")
    categories = []
    if naf and NAF_SANTE.match(naf):
        categories.append("ETAB_SANTE")
        raisons.append("Activité de santé : l'entreprise peut aussi relever de la catégorie « établissements et "
                       "centres de santé » (CP/25-456), à confirmer par la Région.")
    if not active:
        raisons.append("L'entreprise n'est pas active (cessée au répertoire SIRENE).")
    if not gpe:
        hors = [f"{c} ({HORS_REGION[c]})" for c in cps if c in HORS_REGION]
        raisons.append("Aucun établissement actif en Guadeloupe" + (f" : {', '.join(hors)} ne relève pas de la Région Guadeloupe."
                                                                      if hors else f" (codes postaux : {', '.join(cps) or 'inconnus'})."))
    eligible = active and bool(gpe) and (eligible_naf or bool(categories))
    return dict(siren=entreprise.get("siren"), raison_sociale=entreprise.get("nom_complet"), naf=naf, naf_2025=naf25,
                entreprise_active=active, etablissement_guadeloupe=bool(gpe), codes_postaux=cps,
                activite_eligible=eligible_naf, categories_possibles=categories, eligible=eligible,
                nb_biens_exonerables=nb_biens, explication=raisons, avertissement=AVERTISSEMENT)


# --------------------------------------------------------------------------- parcours « entreprise -> produits exonérés »

SQL_PRODUITS = """
SELECT e.code_nc, b.designation AS libelle, e.designation AS libelle_deliberation, e.numero, e.taux_applique,
       COALESCE(bn.code_naf, bn.categorie) AS beneficiaire
FROM exoneration e
JOIN bien b                   ON b.code_nc = e.code_nc
JOIN beneficiaire bn          ON bn.id = e.beneficiaire_id
JOIN v_deliberation_vigueur v ON v.numero = e.numero
WHERE (bn.code_naf IN (SELECT equivalent FROM v_naf_equivalent WHERE code IN (:naf, :naf25)) OR bn.categorie = :cat)
  AND :date >= v.date_debut
  AND (v.date_fin_effective IS NULL OR :date <= v.date_fin_effective)
  AND (v.date_abrogation   IS NULL OR :date <  v.date_abrogation)
  AND (e.date_debut_ligne  IS NULL OR :date >= e.date_debut_ligne)
  AND (e.date_fin_ligne    IS NULL OR :date <= e.date_fin_ligne)
  AND (:nc IS NULL OR e.code_nc = :nc)
ORDER BY e.code_nc, e.taux_applique
"""


def norm_siren_siret(txt):
    s = re.sub(r"\s", "", str(txt or ""))
    if re.fullmatch(r"\d{14}", s):
        return s[:9], s
    if re.fullmatch(r"\d{9}", s):
        return s, None
    raise ErreurSaisie("Saisir un SIREN (9 chiffres) ou un SIRET (14 chiffres)")


def produits_entreprise(con, entreprise, date=None, code_nc=None, valeur_caf=None):
    """Éligibilité, puis liste des biens exonérés pour l'activité de l'entreprise à la date donnée."""
    d = norm_date(date or dt.date.today())
    nc = norm_nc(code_nc)[0] if code_nc else None
    elig = eligibilite(con, entreprise, d)
    res = dict(entreprise=elig, date=d, code_nc=fmt_nc(nc) if nc else None, valeur_caf=valeur_caf,
               produits=[], deliberations=[], message=None, avertissement=AVERTISSEMENT)
    if not elig["eligible"]:
        res["message"] = "Entreprise non éligible : " + " ".join(elig["explication"][1:] or elig["explication"])
        return res

    naf = elig["naf"]
    naf25 = norm_naf(elig["naf_2025"]) if elig.get("naf_2025") else None
    cat = "ETAB_SANTE" if "ETAB_SANTE" in elig["categories_possibles"] else None
    rows = con.execute(SQL_PRODUITS, dict(naf=naf, naf25=naf25, cat=cat, date=d, nc=nc)).fetchall()

    vus = {}
    for r in rows:                                   # un produit = un code NC ; on garde le taux le plus favorable
        if r["code_nc"] in vus:
            if r["numero"] not in vus[r["code_nc"]]["autres_deliberations"] and r["numero"] != vus[r["code_nc"]]["deliberation"]:
                vus[r["code_nc"]]["autres_deliberations"].append(r["numero"])
            continue
        t = tarif(con, r["code_nc"], "", d)
        vus[r["code_nc"]] = dict(code_nc=fmt_nc(r["code_nc"]), libelle=r["libelle"] or r["libelle_deliberation"],
                                 taux_exoneration=r["taux_applique"], taux_normal=t["taux_ome"] if t else None,
                                 taux_omr=(t["taux_omr"] if t and t["taux_omr"] is not None else 2.5),
                                 deliberation=r["numero"], autres_deliberations=[],
                                 beneficiaire=r["beneficiaire"], sous_cas_tarif=bool(t and t["variantes"]))
    produits = list(vus.values())
    for p in produits:
        p["gain_points"] = (round(p["taux_normal"] - p["taux_exoneration"], 2)
                            if p["taux_normal"] is not None else None)
        if valeur_caf is not None and nc and p["gain_points"] is not None:
            p["economie"] = round(float(valeur_caf) * max(0, p["gain_points"]) / 100, 2)
    res["produits"] = produits

    nums = sorted({p["deliberation"] for p in produits} | {n for p in produits for n in p["autres_deliberations"]})
    for n in nums:
        v = con.execute("""SELECT d.numero, d.nature, d.objet, d.date_avis_commission, v.date_debut,
                                  v.date_fin_effective, v.date_fin_initiale, v.prorogee_par
                           FROM deliberation d JOIN v_deliberation_vigueur v ON v.numero = d.numero
                           WHERE d.numero = ?""", (n,)).fetchone()
        res["deliberations"].append(dict(
            numero=n, objet=v["objet"], nature=v["nature"], date_debut=v["date_debut"],
            date_fin=v["date_fin_effective"], date_fin_initiale=v["date_fin_initiale"], prorogee_par=v["prorogee_par"],
            nb_produits=sum(1 for p in produits if p["deliberation"] == n or n in p["autres_deliberations"])))

    if nc and not produits:
        r = rechercher(con, nc, naf=naf if not cat else None, categorie=cat, date=d)
        res["message"] = "Ce produit n'est pas exonéré pour votre activité. " + " ".join(r["explication"])
    elif not produits:
        res["message"] = "Aucun produit exonéré pour votre activité à cette date."
    if cat:
        res["note_categorie"] = ("Votre activité relève de la santé : la liste ci-dessous reprend les biens de la "
                                 "CP/25-456 (établissements et centres de santé). L'éligibilité est à confirmer auprès de la Région.")
    return res


# --------------------------------------------------------------------------- historique (bonus équipe 3)

LIB_STATUT = {"EN_VIGUEUR": "en vigueur", "PAS_ENCORE": "pas encore en vigueur", "EXPIREE": "expirée",
              "ABROGEE": "abrogée", "INCONNU": "inconnu"}


def _statut(v, d):
    """Statut d'une délibération (ligne de v_deliberation_vigueur) à la date d."""
    if v["date_abrogation"] and d >= v["date_abrogation"]:
        return "ABROGEE"
    if not v["date_debut"]:
        return "INCONNU"
    if d < v["date_debut"]:
        return "PAS_ENCORE"
    if v["date_fin_effective"] and d > v["date_fin_effective"]:
        return "EXPIREE"
    return "EN_VIGUEUR"


def historique_deliberation(con, numero, date=None):
    """Chronologie d'une délibération et réponse « à telle date »."""
    num = str(numero).upper().replace(" ", "")
    d = con.execute("SELECT * FROM deliberation WHERE numero = ?", (num,)).fetchone()
    if not d:
        raise ErreurSaisie(f"Délibération inconnue : {numero!r} (ex. CP/25-456)")
    v = con.execute("SELECT * FROM v_deliberation_vigueur WHERE numero = ?", (num,)).fetchone()
    subies = con.execute("""SELECT m.*, s.date_seance FROM modification m JOIN deliberation s ON s.numero = m.source
                            WHERE m.cible = ? ORDER BY m.date_effet""", (num,)).fetchall()
    faites = con.execute("SELECT * FROM modification WHERE source = ? ORDER BY cible", (num,)).fetchall()

    ev = []
    if d["date_seance"]:
        ev.append(dict(date=d["date_seance"], type="ADOPTION", texte=f"Adoptée en séance ({d['organe']})."))
    if d["date_publication"]:
        ev.append(dict(date=d["date_publication"], type="PUBLICATION", texte="Publiée sur le site de la Région."))
    if d["date_debut"]:
        ev.append(dict(date=d["date_debut"], type="ENTREE_EN_VIGUEUR", texte="Entre en vigueur."))
    for m in subies:
        if m["type"] == "PROROGATION":
            ev.append(dict(date=m["date_effet"], type="PROROGATION", par=m["source"],
                           texte=f"Prorogée par {m['source']} : fin repoussée au {fmt_date(m['nouvelle_date_fin'])}."))
        else:
            ev.append(dict(date=m["date_effet"], type="ABROGATION", par=m["source"],
                           texte=f"Abrogée par {m['source']}."))
    for m in faites:
        verbe = "Proroge" if m["type"] == "PROROGATION" else "Abroge"
        ev.append(dict(date=m["date_effet"], type=f"{m['type']}_EMISE", cible=m["cible"],
                       texte=f"{verbe} {m['cible']}" + (f" jusqu'au {fmt_date(m['nouvelle_date_fin'])}." if m["nouvelle_date_fin"] else ".")))
    if d["date_fin"]:
        fin_txt = "Fin initialement prévue." if v["prorogee_par"] else "Fin d'application."
        ev.append(dict(date=d["date_fin"], type="FIN_INITIALE", texte=fin_txt))
    if v["prorogee_par"]:
        ev.append(dict(date=v["date_fin_effective"], type="FIN_EFFECTIVE", texte="Fin d'application après prorogation."))
    ordre = ["ADOPTION", "PUBLICATION", "ENTREE_EN_VIGUEUR", "ABROGATION_EMISE", "PROROGATION_EMISE",
             "PROROGATION", "ABROGATION", "FIN_INITIALE", "FIN_EFFECTIVE"]
    ev.sort(key=lambda e: (e["date"] or "9999", ordre.index(e["type"])))

    rep = None
    if date:
        dd = norm_date(date)
        st = _statut(v, dd)
        phrases = {
            "EN_VIGUEUR": f"Le {fmt_date(dd)}, {num} est en vigueur"
                          + (f" (jusqu'au {fmt_date(v['date_fin_effective'])}"
                             + (f", grâce à la prorogation par {v['prorogee_par']}" if v["prorogee_par"] and d["date_fin"] and dd > d["date_fin"] else "")
                             + ")." if v["date_fin_effective"] else ", sans date de fin."),
            "PAS_ENCORE": f"Le {fmt_date(dd)}, {num} n'est pas encore en vigueur (elle s'applique à partir du {fmt_date(v['date_debut'])}).",
            "EXPIREE": f"Le {fmt_date(dd)}, {num} a expiré (fin le {fmt_date(v['date_fin_effective'])}"
                       + (f", prorogation par {v['prorogee_par']} comprise" if v["prorogee_par"] else "") + ").",
            "ABROGEE": f"Le {fmt_date(dd)}, {num} n'est plus applicable : abrogée par {v['abrogee_par']} le {fmt_date(v['date_abrogation'])}.",
            "INCONNU": f"Le {fmt_date(dd)}, le statut de {num} est inconnu : son texte n'est pas dans le corpus "
                       f"(seule son abrogation au {fmt_date(v['date_abrogation'])} est connue).",
        }
        rep = dict(date=dd, statut=st, libelle=LIB_STATUT[st], phrase=phrases[st])
        # si la réponse dépend d'une prorogation, on le dit aussi pour la date d'avant
        if v["prorogee_par"] and d["date_fin"] and st == "EN_VIGUEUR" and dd > d["date_fin"]:
            rep["sans_prorogation"] = f"Sans {v['prorogee_par']}, elle aurait expiré le {fmt_date(d['date_fin'])}."

    nb = con.execute("SELECT COUNT(*) FROM exoneration WHERE numero = ?", (num,)).fetchone()[0]
    return dict(numero=num, organe=d["organe"], nature=d["nature"], objet=d["objet"],
                texte_disponible=d["fichier"] is not None, nb_lignes=nb,
                date_debut=v["date_debut"], date_fin_initiale=v["date_fin_initiale"], date_fin_effective=v["date_fin_effective"],
                prorogee_par=v["prorogee_par"], abrogee_par=v["abrogee_par"], date_abrogation=v["date_abrogation"],
                evenements=ev, a_la_date=rep)


def historique_bien(con, code_nc, naf=None, categorie=None, date=None):
    """Périodes pendant lesquelles un bien a été exonéré pour un bénéficiaire, toutes délibérations confondues."""
    nc, _ = norm_nc(code_nc)
    naf, cat = beneficiaire(con, naf, categorie)
    rows = con.execute(SQL_CANDIDATES, dict(nc=nc, naf=naf, cat=cat)).fetchall()
    periodes = []
    for r in rows:
        debut = max(x for x in (r["date_debut"], r["date_debut_ligne"]) if x) if (r["date_debut"] or r["date_debut_ligne"]) else None
        fins = [x for x in (r["date_fin_effective"], r["date_fin_ligne"]) if x]
        if r["date_abrogation"]:
            ab = (dt.date.fromisoformat(r["date_abrogation"]) - dt.timedelta(days=1)).isoformat()
            fins.append(ab)
        fin = min(fins) if fins else None
        periodes.append(dict(deliberation=r["numero"], beneficiaire=r["code_naf"] or r["categorie"],
                             taux_applique=r["taux_applique"], date_debut=debut, date_fin=fin,
                             prorogee_par=r["prorogee_par"], abrogee_par=r["abrogee_par"]))
    periodes.sort(key=lambda p: (p["date_debut"] or "", p["deliberation"]))
    rep = None
    if date:
        dd = norm_date(date)
        actives = [p for p in periodes if (not p["date_debut"] or dd >= p["date_debut"]) and (not p["date_fin"] or dd <= p["date_fin"])]
        if actives:
            p = min(actives, key=lambda x: x["taux_applique"])
            rep = dict(date=dd, exonere=True, deliberation=p["deliberation"],
                       phrase=f"Le {fmt_date(dd)}, ce bien est exonéré par {p['deliberation']} au taux de {p['taux_applique']:g} %.")
        else:
            rep = dict(date=dd, exonere=False, deliberation=None,
                       phrase=f"Le {fmt_date(dd)}, aucune délibération n'exonère ce bien pour ce bénéficiaire.")
    return dict(code_nc=fmt_nc(nc), beneficiaire=naf or cat, periodes=periodes, a_la_date=rep,
                limite="Les délibérations abrogées en août 2025 (annexe I d'AP/25-15) ne sont connues que par leur numéro : "
                       "les exonérations qu'elles accordaient avant cette date ne figurent pas ici.")
