"""Base Adresse Nationale : normalisation d'une adresse saisie et détection des locaux d'angle.

Le service BAN est aujourd'hui servi par la Géoplateforme de l'IGN (data.geopf.fr/geocodage), même format
que l'ancienne api-adresse.data.gouv.fr.
"""
from dataclasses import dataclass
from typing import Any

import streamlit as st

from adresses import normaliser_voie
from http_client import get_json

BAN_SEARCH_URL = "https://data.geopf.fr/geocodage/search"
BAN_REVERSE_URL = "https://data.geopf.fr/geocodage/reverse"
CACHE_TTL_S = 86_400
SCORE_MIN = 0.45              # en dessous, la BAN a deviné plutôt que reconnu l'adresse
ANGLE_DISTANCE_MAX_M = 22     # un numéro d'une autre rue à moins de 22 m : le local fait probablement l'angle
VOISINS_MAX = 15


@dataclass(frozen=True)
class AdresseBan:
    """Adresse normalisée : « 7 Rue de la Loge 34000 Montpellier », code INSEE 34172, voie BAN 34172_3300."""
    libelle: str
    numero: str          # « 7 », « 11bis »
    rue: str             # « Rue de la Loge » (forme BAN)
    voie: str            # « RUE DE LA LOGE » (forme normalisée, comparable aux autres sources)
    code_postal: str
    commune: str
    code_insee: str
    id_ban: str          # identifiant BAN de l'adresse (34172_3300_00007)
    latitude: float
    longitude: float
    score: float
    type: str            # housenumber, street…

    @property
    def id_voie(self) -> str:
        """« 34172_3300 » : identifiant BAN de la voie (l'id d'adresse sans le numéro)."""
        morceaux = self.id_ban.split("_")
        return "_".join(morceaux[:2]) if len(morceaux) >= 2 else self.id_ban

    @property
    def est_numerotee(self) -> bool:
        return self.type == "housenumber" and bool(self.numero)


@dataclass(frozen=True)
class AdresseVoisine:
    """Numéro d'une autre rue tout proche : piste pour un local d'angle immatriculé sur la rue adjacente."""
    libelle: str
    rue: str
    distance_m: int


def lire_feature(feature: dict[str, Any]) -> AdresseBan | None:
    """Une réponse BAN (GeoJSON) → AdresseBan, ou None si la réponse est inexploitable."""
    p = feature.get("properties") or {}
    coords = (feature.get("geometry") or {}).get("coordinates") or []
    if len(coords) != 2 or not p.get("label"):
        return None
    rue = p.get("street") or p.get("name") or ""
    numero = str(p.get("housenumber") or "")
    return AdresseBan(
        libelle=p["label"], numero=numero, rue=rue,
        voie=normaliser_voie(f"{numero or 1} {rue}"), code_postal=str(p.get("postcode") or ""),
        commune=p.get("city") or "", code_insee=str(p.get("citycode") or ""), id_ban=str(p.get("id") or ""),
        latitude=float(coords[1]), longitude=float(coords[0]), score=float(p.get("score") or 0),
        type=p.get("type") or "",
    )


def lire_voisins(reponse: dict[str, Any], rue_cherchee: str) -> list[AdresseVoisine]:
    """Numéros d'autres rues à moins de ANGLE_DISTANCE_MAX_M, le plus proche par rue (une suggestion par rue)."""
    voie_cherchee = normaliser_voie(f"1 {rue_cherchee}")
    par_rue: dict[str, AdresseVoisine] = {}
    for feature in reponse.get("features") or []:
        p = feature.get("properties") or {}
        rue, distance = p.get("street") or "", p.get("distance")
        if not rue or distance is None or normaliser_voie(f"1 {rue}") == voie_cherchee:
            continue
        if float(distance) > ANGLE_DISTANCE_MAX_M:
            continue
        voisin = AdresseVoisine(libelle=p.get("label", ""), rue=rue, distance_m=round(float(distance)))
        if rue not in par_rue or voisin.distance_m < par_rue[rue].distance_m:
            par_rue[rue] = voisin
    return sorted(par_rue.values(), key=lambda v: v.distance_m)


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def chercher(texte: str, limite: int = 5, jeton: int = 0) -> list[AdresseBan]:
    """Suggestions normalisées pour une adresse saisie (la meilleure en tête)."""
    texte = (texte or "").strip()
    if len(texte) < 3:
        return []
    reponse = get_json(BAN_SEARCH_URL, params={"q": texte[:200], "limit": str(limite), "autocomplete": "1"})
    adresses = [a for f in reponse.get("features") or [] if (a := lire_feature(f))]
    return [a for a in adresses if a.score >= SCORE_MIN]


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def voisins_angle(adresse: AdresseBan, jeton: int = 0) -> list[AdresseVoisine]:
    """Adresses des rues adjacentes à moins de 22 m : le local est peut-être immatriculé sous l'une d'elles."""
    reponse = get_json(BAN_REVERSE_URL, params={
        "lon": f"{adresse.longitude:.6f}", "lat": f"{adresse.latitude:.6f}", "type": "housenumber",
        "limit": str(VOISINS_MAX),
    })
    return lire_voisins(reponse, adresse.rue)
