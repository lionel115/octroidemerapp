"""Client de l'API Recherche d'entreprises (gratuite, sans clé), avec cache local.

Le cache (data/sirene_cache/<siren>.json) sert de repli si l'API ne répond pas, et rend les tests
reproductibles hors ligne. Chaque réponse réussie de l'API met le cache à jour.
"""
import json
import os
import re
from pathlib import Path

import httpx

URL = "https://recherche-entreprises.api.gouv.fr/search"
CACHE = Path(__file__).resolve().parent.parent / "data" / "sirene_cache"
HORS_LIGNE = os.environ.get("SIRENE_OFFLINE") == "1"


class EntrepriseIntrouvable(LookupError):
    pass


def norm_siren(txt):
    s = re.sub(r"\s", "", str(txt))
    if not re.fullmatch(r"\d{9}", s):
        raise ValueError(f"SIREN invalide : {txt!r} (9 chiffres attendus)")
    return s


def chercher(siren):
    """Renvoie (entreprise, source) avec source = 'api' ou 'cache'."""
    siren = norm_siren(siren)
    fichier = CACHE / f"{siren}.json"
    erreur = None
    if not HORS_LIGNE:
        try:
            r = httpx.get(URL, params={"q": siren}, timeout=6)
            r.raise_for_status()
            for e in r.json().get("results", []):
                if e.get("siren") == siren:
                    CACHE.mkdir(parents=True, exist_ok=True)
                    fichier.write_text(json.dumps(e, ensure_ascii=False, indent=2), encoding="utf-8")
                    return e, "api"
            raise EntrepriseIntrouvable(f"SIREN {siren} inconnu de l'API Recherche d'entreprises")
        except EntrepriseIntrouvable:
            raise
        except Exception as exc:                      # réseau, timeout, 429…
            erreur = exc
    if fichier.exists():
        return json.loads(fichier.read_text(encoding="utf-8")), "cache"
    raise EntrepriseIntrouvable(f"API Recherche d'entreprises indisponible ({erreur}) et SIREN {siren} absent du cache")
