"""Établissements passés et présents d'une adresse, via l'API Recherche d'entreprises (Sirene + RNE, gratuite).

L'API fait une recherche plein texte : « 7 rue de la Loge » ramène aussi des « 364 rue Louis Lépine ». On ne garde
donc que les établissements dont la clé d'adresse (numéro + indice + voie normalisée) est exactement celle du
local, et on parcourt quelques pages de résultats tant qu'elles en apportent.
"""
import re
from dataclasses import dataclass
from typing import Any

import streamlit as st

from config import ENTREPRISES_URL
from http_client import get_json
from services import cle_local

CACHE_TTL_S = 86_400
PAR_PAGE = 25
PAGES_MAX = 8            # 200 résultats : au-delà, la pertinence de la recherche plein texte s'effondre
PAGES_VIDES_MAX = 2      # deux pages de suite sans établissement à l'adresse : on arrête
SIRET_RE = re.compile(r"^\d{14}$")
SIREN_RE = re.compile(r"^\d{9}$")


@dataclass(frozen=True)
class Etablissement:
    """Un établissement Sirene, avec ce que l'on sait de son entreprise."""
    siret: str
    siren: str
    nic: str
    nom: str                    # dénomination de l'entreprise
    enseigne: str               # enseigne ou nom commercial de l'établissement (vide si non déclaré)
    naf: str
    adresse: str
    cle: str                    # clé du local (services.cle_local)
    actif: bool
    date_creation: str          # ISO ; date d'ouverture de l'établissement au répertoire
    date_fermeture: str         # ISO ; vide si active, ou fermée sans date publiée
    est_siege: bool
    nb_etablissements: int      # de l'entreprise, toutes adresses confondues (0 : inconnu)
    nature_juridique: str       # code INSEE (1000 = entrepreneur individuel)
    dirigeants: tuple[str, ...]
    ca: int | None              # dernier chiffre d'affaires publié (entreprise), None si non publié
    resultat_net: int | None
    annee_finances: str         # exercice du dernier CA publié
    latitude: float | None
    longitude: float | None

    @property
    def libelle(self) -> str:
        return f"{self.enseigne} ({self.nom})" if self.enseigne and self.enseigne != self.nom else self.nom

    @property
    def entreprise_individuelle(self) -> bool:
        return self.nature_juridique.startswith("1")


def _flottant(valeur: Any) -> float | None:
    try:
        return float(valeur)
    except (TypeError, ValueError):
        return None


def _dirigeants(entreprise: dict[str, Any]) -> tuple[str, ...]:
    noms = []
    for d in entreprise.get("dirigeants") or []:
        nom = d.get("denomination") or " ".join(filter(None, [d.get("prenoms"), d.get("nom")]))
        if nom:
            noms.append(f"{nom.strip()} ({d['qualite']})" if d.get("qualite") else nom.strip())
    return tuple(noms)


def _derniere_annee(finances: dict[str, Any] | None) -> tuple[str, int | None, int | None]:
    if not finances:
        return "", None, None
    annee = max(finances)
    valeurs = finances.get(annee) or {}
    return annee, valeurs.get("ca"), valeurs.get("resultat_net")


def lire_etablissement(entreprise: dict[str, Any], etab: dict[str, Any]) -> Etablissement:
    siret = str(etab.get("siret") or "")
    enseignes = [e for e in (etab.get("liste_enseignes") or []) if e]
    annee, ca, resultat = _derniere_annee(entreprise.get("finances"))
    return Etablissement(
        siret=siret, siren=siret[:9] or str(entreprise.get("siren") or ""), nic=siret[9:],
        nom=entreprise.get("nom_complet") or entreprise.get("nom_raison_sociale") or "",
        enseigne=(enseignes[0] if enseignes else etab.get("nom_commercial") or "").strip(),
        naf=etab.get("activite_principale") or entreprise.get("activite_principale") or "",
        adresse=etab.get("adresse") or "", cle=cle_local.cle_texte(etab.get("adresse") or ""),
        actif=etab.get("etat_administratif") == "A",
        date_creation=etab.get("date_creation") or etab.get("date_debut_activite") or "",
        date_fermeture=etab.get("date_fermeture") or "",
        est_siege=bool(etab.get("est_siege")),
        nb_etablissements=int(entreprise.get("nombre_etablissements") or 0),
        nature_juridique=str(entreprise.get("nature_juridique") or ""),
        dirigeants=_dirigeants(entreprise), ca=ca, resultat_net=resultat, annee_finances=annee,
        latitude=_flottant(etab.get("latitude")), longitude=_flottant(etab.get("longitude")),
    )


def lire_page(reponse: dict[str, Any]) -> list[Etablissement]:
    """Tous les établissements d'une page de résultats (ceux qui correspondent à la recherche)."""
    etabs = []
    for entreprise in reponse.get("results") or []:
        # Recherche par SIREN : pas d'établissement « correspondant », seulement le siège
        candidats = entreprise.get("matching_etablissements") or [entreprise.get("siege") or {}]
        etabs.extend(lire_etablissement(entreprise, etab) for etab in candidats if etab.get("siret"))
    return etabs


def a_l_adresse(etabs: list[Etablissement], cles: set[str]) -> list[Etablissement]:
    """Établissements situés exactement au local (une des clés), sans doublon de SIRET."""
    vus: dict[str, Etablissement] = {}
    for e in etabs:
        if e.cle in cles and e.siret not in vus:
            vus[e.siret] = e
    return list(vus.values())


def _rechercher(params: dict[str, str]) -> dict[str, Any]:
    return get_json(ENTREPRISES_URL, params={**params, "per_page": str(PAR_PAGE)})


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def etablissements_a_adresse(numero: str, rue: str, code_insee: str, jeton: int = 0) -> list[Etablissement]:
    """Établissements (actifs et fermés) immatriculés à ce numéro de cette rue."""
    cible = cle_local.cle_texte(f"{numero} {rue}")
    trouves: list[Etablissement] = []
    vides = 0
    for page in range(1, PAGES_MAX + 1):
        reponse = _rechercher({"q": f"{numero} {rue}", "code_commune": code_insee, "page": str(page)})
        ici = a_l_adresse(lire_page(reponse), {cible})
        trouves.extend(ici)
        vides = 0 if ici else vides + 1
        if vides >= PAGES_VIDES_MAX or page >= int(reponse.get("total_pages") or 1):
            break
    return a_l_adresse(trouves, {cible})


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def rechercher_nom(texte: str, code_insee: str = "", jeton: int = 0) -> list[Etablissement]:
    """Établissements dont l'entreprise ou l'enseigne correspond au texte (dans la commune si précisée)."""
    params = {"q": texte.strip()[:120], "page": "1"}
    if code_insee:
        params["code_commune"] = code_insee
    return lire_page(_rechercher(params))


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def rechercher_numero(numero: str, jeton: int = 0) -> list[Etablissement]:
    """Établissement d'un SIRET, ou établissements d'un SIREN (pour en choisir un)."""
    chiffres = re.sub(r"\D", "", numero or "")
    if not (SIRET_RE.match(chiffres) or SIREN_RE.match(chiffres)):
        raise ValueError("Un SIRET compte 14 chiffres, un SIREN 9.")
    etabs = lire_page(_rechercher({"q": chiffres, "page": "1"}))
    if SIRET_RE.match(chiffres):
        return [e for e in etabs if e.siret == chiffres] or etabs
    return [e for e in etabs if e.siren == chiffres]
