"""Pouvoir d'achat local : les communes les plus aisées autour d'une ville, et la place de la ville parmi elles.

Revenu = niveau de vie médian de l'INSEE (Filosofi : revenu disponible par unité de consommation, après impôts et
prestations), lu sur l'API Melodi. Distances à vol d'oiseau entre les centres des communes (API Découpage
administratif). L'argument : ces habitants aisés sont des clients à portée de voiture du centre-ville.
"""
import json
import math
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

from http_client import get_json

MELODI_URL = "https://api.insee.fr/melodi/data/DS_FILOSOFI_CC"
MESURE = "MED_SL"                     # médiane du niveau de vie
COMMUNES_URL = "https://geo.api.gouv.fr/communes"
RAYON_DEFAUT_KM = 50
TOP_DEFAUT = 10
PAQUET = 100                          # communes par requête Melodi (l'adresse reste courte)
RAYON_TERRE_KM = 6371.0
DUREE_CACHE_S = 30 * 24 * 3600        # les millésimes INSEE changent une fois par an
CACHE = Path(__file__).resolve().parent / "cache"


@dataclass(frozen=True)
class Lieu:
    code: str
    nom: str
    departement: str
    population: int
    lon: float
    lat: float


@dataclass(frozen=True)
class Voisine:
    lieu: Lieu
    distance_km: float
    revenu: float
    ecart_pct: float | None           # par rapport à la ville étudiée


@dataclass(frozen=True)
class Diagnostic:
    ville: Lieu
    rayon_km: int
    annee: str
    population_min: int
    revenu_ville: float | None
    top: list[Voisine]
    rang: int | None                  # place de la ville parmi les communes du rayon (1 = la plus aisée)
    nb_classees: int                  # communes du rayon avec un revenu publié, ville comprise
    sans_donnee: int                  # communes du rayon sans revenu publié (trop petites : secret statistique)
    communes_plus_aisees: int
    habitants_plus_aises: int

    def argumentaire(self) -> str:
        v, r = self.ville.nom, self.rayon_km
        if not self.top:
            return f"Aucune commune à moins de {r} km de {v} n'a de revenu médian publié par l'INSEE."
        noms = ", ".join(c.lieu.nom for c in self.top[:3])
        taille = f" de plus de {_n(self.population_min)} habitants" if self.population_min else ""
        habitants = sum(c.lieu.population for c in self.top)
        texte = (f"À moins de {r} km de {v}, les {len(self.top)} communes{taille} les plus aisées ({noms}…) comptent "
                 f"{_n(habitants)} habitants, avec un revenu médian de {_euros(self.top[-1].revenu)} à "
                 f"{_euros(self.top[0].revenu)} par an.")
        if self.revenu_ville is not None:
            texte += (f" {_n(self.habitants_plus_aises)} habitants vivent dans les {self.communes_plus_aisees} "
                      f"communes{taille} du rayon plus aisées que {v} ({_euros(self.revenu_ville)}) : une clientèle à portée "
                      "de voiture, que l'accessibilité du centre-ville permet d'attirer.")
        return texte


def _n(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ")


def _euros(x: float) -> str:
    return f"{_n(x)} €"


# --- Communes et distances -------------------------------------------------------------------------------------

def distance_km(a: Lieu, b: Lieu) -> float:
    """Distance à vol d'oiseau (formule de haversine)."""
    p1, p2 = math.radians(a.lat), math.radians(b.lat)
    dp, dl = p2 - p1, math.radians(b.lon - a.lon)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * RAYON_TERRE_KM * math.asin(math.sqrt(h))


def voisines(ville: Lieu, lieux: list[Lieu], rayon_km: float) -> list[Lieu]:
    return [l for l in lieux if l.code != ville.code and distance_km(ville, l) <= rayon_km]


def _frais(fichier: Path) -> bool:
    return fichier.exists() and time.time() - fichier.stat().st_mtime < DUREE_CACHE_S


def communes_france() -> list[Lieu]:
    """Toutes les communes avec leur centre et leur population (≈ 35 000, gardées 30 jours sur disque)."""
    fichier = CACHE / "communes_centres.json"
    if _frais(fichier):
        brut = json.loads(fichier.read_text(encoding="utf-8"))
    else:
        brut = get_json(COMMUNES_URL, {"fields": "nom,code,centre,population,codeDepartement", "format": "json"})
        fichier.parent.mkdir(parents=True, exist_ok=True)
        fichier.write_text(json.dumps(brut, ensure_ascii=False), encoding="utf-8")
    return [Lieu(r["code"], r["nom"], r.get("codeDepartement", ""), int(r.get("population") or 0),
                 *r["centre"]["coordinates"]) for r in brut if r.get("centre")]


# --- Revenus INSEE ---------------------------------------------------------------------------------------------

def lire_melodi(reponse: dict) -> tuple[dict[str, float], str]:
    """{code commune: niveau de vie médian}, millésime. Les communes non diffusées n'ont pas de valeur."""
    revenus, annee = {}, ""
    for o in reponse.get("observations", []):
        valeur = o.get("measures", {}).get("OBS_VALUE_NIVEAU", {}).get("value")
        dims = o.get("dimensions", {})
        annee = max(annee, dims.get("TIME_PERIOD", ""))
        if valeur is not None:
            revenus[dims["GEO"].rsplit("-", 1)[-1]] = float(valeur)
    return revenus, annee


def _interroger_melodi(codes: list[str]) -> tuple[dict[str, float], str]:
    requete = urlencode([("FILOSOFI_MEASURE", MESURE), ("maxResult", str(len(codes) * 2))]
                        + [("GEO", f"COM-{c}") for c in codes])
    return lire_melodi(get_json(f"{MELODI_URL}?{requete}"))


def revenus_medians(codes: list[str]) -> tuple[dict[str, float], str]:
    """Niveaux de vie médians des communes demandées ; cache sur disque (les absentes y sont notées null)."""
    fichier = CACHE / "filosofi_med_sl.json"
    cache = json.loads(fichier.read_text(encoding="utf-8")) if _frais(fichier) else {"annee": "", "revenus": {}}
    manquants = [c for c in dict.fromkeys(codes) if c not in cache["revenus"]]
    for i in range(0, len(manquants), PAQUET):
        paquet = manquants[i:i + PAQUET]
        trouves, annee = _interroger_melodi(paquet)
        cache["annee"] = max(cache["annee"], annee)
        cache["revenus"].update({c: trouves.get(c) for c in paquet})
    if manquants:
        fichier.parent.mkdir(parents=True, exist_ok=True)
        fichier.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return {c: cache["revenus"][c] for c in codes if cache["revenus"].get(c) is not None}, cache["annee"]


# --- Diagnostic ------------------------------------------------------------------------------------------------

def diagnostiquer(ville: Lieu, lieux: list[Lieu], revenus: dict[str, float], annee: str,
                  rayon_km: int = RAYON_DEFAUT_KM, top: int = TOP_DEFAUT, population_min: int = 0) -> Diagnostic:
    """`population_min` écarte les plus petites communes (classement, rang et habitants comptés)."""
    proches = [l for l in voisines(ville, lieux, rayon_km) if l.population >= population_min]
    revenu_ville = revenus.get(ville.code)
    classees = sorted((l for l in proches if l.code in revenus), key=lambda l: -revenus[l.code])
    plus_aisees = [l for l in classees if revenu_ville is not None and revenus[l.code] > revenu_ville]
    meilleures = [Voisine(l, round(distance_km(ville, l), 1), revenus[l.code],
                          round((revenus[l.code] / revenu_ville - 1) * 100, 1) if revenu_ville else None)
                  for l in classees[:top]]
    return Diagnostic(
        ville=ville, rayon_km=rayon_km, annee=annee, population_min=population_min, revenu_ville=revenu_ville, top=meilleures,
        rang=len(plus_aisees) + 1 if revenu_ville is not None else None,
        nb_classees=len(classees) + (revenu_ville is not None), sans_donnee=len(proches) - len(classees),
        communes_plus_aisees=len(plus_aisees), habitants_plus_aises=sum(l.population for l in plus_aisees),
    )


def analyser(code_ville: str, rayon_km: int = RAYON_DEFAUT_KM, top: int = TOP_DEFAUT,
             population_min: int = 0) -> Diagnostic:
    """Tout en un : communes, revenus INSEE du rayon, diagnostic."""
    lieux = communes_france()
    ville = next((l for l in lieux if l.code == code_ville), None)
    if ville is None:
        raise ValueError(f"Commune inconnue : {code_ville}")
    codes = [ville.code] + [l.code for l in voisines(ville, lieux, rayon_km)]
    revenus, annee = revenus_medians(codes)
    return diagnostiquer(ville, lieux, revenus, annee, rayon_km, top, population_min)
