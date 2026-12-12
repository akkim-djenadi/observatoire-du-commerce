"""BODACC (open data DILA) : ventes de fonds, procédures collectives, dépôts de comptes et radiations.

Deux portes d'entrée, croisées ensuite par la réconciliation :
- par adresse : les ventes de fonds publiées pour un établissement situé dans la rue (filtrées au numéro près) ;
- par SIREN : toutes les annonces d'un exploitant (procédures, comptes, radiation, ventes où il est cédant).
"""
import json
import re
from dataclasses import dataclass
from datetime import date
from typing import Any

import streamlit as st

from bodacc import format_adresse, parse_annonce
from classify import type_procedure
from config import BODACC_EXPORT_URL
from http_client import get_json
from services import cle_local

CACHE_TTL_S = 86_400
DEBUT_ARCHIVES = "2008"   # les annonces en ligne commencent en janvier 2008
_PRIX_RE = re.compile(r"prix(?: stipulé| global)?\s*(?:de|:)?\s*([\d\s.,]+?)\s*(?:euros?|eur\b|€)", re.I)
_DATE_ACTE_RE = re.compile(r"(?:en date du|acte du|sous seing privé du)\s*(\d{1,2})/(\d{1,2})/(\d{4})", re.I)
_SIREN_RE = re.compile(r"\D")
_GUILLEMETS_RE = re.compile(r"[\"\\]")


# --- Lecture des champs ----------------------------------------------------------------------------------
def _json(valeur: Any) -> Any:
    if not valeur:
        return {}
    if isinstance(valeur, str):
        try:
            return json.loads(valeur)
        except json.JSONDecodeError:
            return {}
    return valeur


def _liste(valeur: Any) -> list[dict[str, Any]]:
    if isinstance(valeur, list):
        return [v for v in valeur if isinstance(v, dict)]
    return [valeur] if isinstance(valeur, dict) else []


def _objet(valeur: Any) -> dict[str, Any]:
    """Champ JSON attendu comme objet ; s'il est publié en tableau, son premier objet."""
    v = _json(valeur)
    if isinstance(v, list):
        v = next((x for x in v if isinstance(x, dict)), {})
    return v if isinstance(v, dict) else {}


def _blocs(valeur: Any, cle: str) -> list[dict[str, Any]]:
    """Éléments d'une liste BODACC, publiée soit {cle: objet ou [objets]}, soit [{cle: objet}, …]."""
    v = _json(valeur)
    enveloppes = v if isinstance(v, list) else [v]
    blocs: list[dict[str, Any]] = []
    for e in enveloppes:
        if isinstance(e, dict) and e:
            blocs.extend(_liste(e[cle]) if cle in e else [e])
    return blocs


def _texte(valeur: Any) -> str:
    if isinstance(valeur, list):
        return ", ".join(str(v) for v in valeur if v)
    return str(valeur).strip() if valeur else ""


def _personne(bloc: Any) -> tuple[str, str]:
    """(nom, SIREN) d'une personne BODACC (morale ou physique) ; plusieurs personnes : noms réunis, premier SIREN."""
    noms, sirens = [], []
    for p in _blocs(bloc, "personne"):
        noms.append(_texte(p.get("denomination"))
                    or " ".join(filter(None, [_texte(p.get("nom")), _texte(p.get("prenom"))])))
        siren = _SIREN_RE.sub("", str((p.get("numeroImmatriculation") or {}).get("numeroIdentification") or ""))
        if len(siren) == 9:
            sirens.append(siren)
    return " et ".join(n for n in noms if n), (sirens[0] if sirens else "")


def id_rectifie(raw: dict[str, Any]) -> str:
    """Identifiant de l'annonce qu'un avis rectificatif remplace (« A20140251 » + « 1969 »), vide sinon."""
    precedent = _objet(raw.get("parutionavisprecedent"))
    if not precedent.get("numeroParution") or not precedent.get("numeroAnnonce"):
        return ""
    lettre = (precedent.get("nomPublication") or "BODACC A").strip()[-1:].upper()
    return f"{lettre}{precedent['numeroParution']}{precedent['numeroAnnonce']}"


def montant(texte: str) -> float | None:
    """« au prix stipulé de 420000.00 euros » → 420000.0 ; « 1 250 000,00 EUR » → 1250000.0."""
    m = _PRIX_RE.search(texte or "")
    if not m:
        return None
    brut = m.group(1).replace(" ", "").replace(" ", "").strip(".,")
    if "," in brut and "." in brut:                       # 1.250.000,00
        brut = brut.replace(".", "").replace(",", ".")
    elif "," in brut:
        brut = brut.replace(",", ".")
    elif brut.count(".") > 1:                              # 1.250.000
        brut = brut.replace(".", "")
    try:
        valeur = float(brut)
    except ValueError:
        return None
    return valeur if valeur > 0 else None


def date_acte(descriptif: str, commencement: str, parution: str) -> tuple[str, bool]:
    """Date d'effet de la vente (ISO) et vrai si c'est la date de l'acte ou d'entrée en jouissance publiée.

    À défaut, la date de parution au BODACC sert de repère (faux) : elle a souvent plusieurs semaines de retard.
    """
    if m := _DATE_ACTE_RE.search(descriptif or ""):
        j, mo, a = (int(x) for x in m.groups())
        try:
            return date(a, mo, j).isoformat(), True
        except ValueError:
            pass
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", commencement or ""):
        return commencement, True
    return parution, False


# --- Objets métier ---------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Cession:
    """Vente (ou apport, location-gérance) d'un fonds publiée au BODACC A."""
    id: str
    rectifie: str              # id de l'annonce que celle-ci rectifie
    date_parution: str
    date_effet: str            # date de l'acte ou d'entrée en jouissance, sinon la parution
    date_effet_publiee: bool   # faux : date de parution utilisée faute de mieux
    categorie: str
    prix: float | None
    acquereur: str
    siren_acquereur: str
    cedant: str
    siren_cedant: str
    activite: str
    adresse: str
    cles: tuple[str, ...]      # clés du local (plusieurs pour un fonds d'angle)
    url: str


@dataclass(frozen=True)
class AvisProcedure:
    id: str
    rectifie: str
    siren: str
    nom: str
    date_parution: str
    date_jugement: str
    nature: str
    type: str                  # classify.type_procedure
    adresse_siege: str
    complement: str
    url: str


@dataclass(frozen=True)
class DepotComptes:
    id: str
    siren: str
    date_parution: str
    date_cloture: str
    confidentiel: bool
    type_depot: str

    @property
    def exercice(self) -> str:
        return self.date_cloture[:4]


@dataclass(frozen=True)
class Radiation:
    siren: str
    date_parution: str


def lire_cession(raw: dict[str, Any]) -> list[Cession]:
    """Une annonce de vente → une cession par établissement vendu (souvent un seul)."""
    acte = _objet(raw.get("acte"))
    vente = _objet(acte.get("vente"))
    acquereur, siren_acq = _personne(raw.get("listepersonnes"))
    cedant, siren_ced = _personne(raw.get("listeprecedentproprietaire") or raw.get("listeprecedentexploitant"))
    effet, publiee = date_acte(_texte(acte.get("descriptif")), _texte(acte.get("dateCommencementActivite")),
                               raw.get("dateparution", ""))
    etabs = _blocs(raw.get("listeetablissements"), "etablissement")
    cessions = []
    for i, etab in enumerate(etabs or [{}]):
        adresse = format_adresse(etab.get("adresse"))
        cessions.append(Cession(
            id=f"{raw.get('id', '')}#{i}" if len(etabs) > 1 else raw.get("id", ""), rectifie=id_rectifie(raw),
            date_parution=raw.get("dateparution", ""), date_effet=effet, date_effet_publiee=publiee,
            categorie=_texte(vente.get("categorieVente")) or _texte(acte.get("categorieCreation")) or "Vente",
            prix=montant(_texte(etab.get("origineFonds"))), acquereur=acquereur, siren_acquereur=siren_acq,
            cedant=cedant, siren_cedant=siren_ced, activite=_texte(etab.get("activite")), adresse=adresse,
            cles=tuple(cle_local.cles_multiples(adresse)), url=raw.get("url_complete", ""),
        ))
    return cessions


def lire_procedure(raw: dict[str, Any]) -> AvisProcedure:
    a = parse_annonce(raw)
    return AvisProcedure(
        id=a.id, rectifie=id_rectifie(raw), siren=a.siren, nom=a.nom, date_parution=a.date_parution,
        date_jugement=a.date_jugement or a.date_parution, nature=a.nature, type=type_procedure(a.nature),
        adresse_siege=a.adresse, complement=a.complement, url=a.url,
    )


def lire_depot(raw: dict[str, Any], siren: str) -> DepotComptes | None:
    depot = _objet(raw.get("depot"))
    type_depot = _texte(depot.get("typeDepot"))
    if not depot.get("dateCloture") or "comptes" not in type_depot.lower():
        return None
    return DepotComptes(
        id=raw.get("id", ""), siren=siren, date_parution=raw.get("dateparution", ""),
        date_cloture=str(depot["dateCloture"]), type_depot=type_depot,
        confidentiel="confidentialit" in _texte(depot.get("descriptif")).lower(),
    )


@dataclass(frozen=True)
class AnnoncesSiren:
    """Tout ce que le BODACC publie sur un SIREN, trié par famille."""
    procedures: tuple[AvisProcedure, ...]
    depots: tuple[DepotComptes, ...]
    cessions: tuple[Cession, ...]
    radiations: tuple[Radiation, ...]


def trier_annonces(siren: str, brutes: list[dict[str, Any]]) -> AnnoncesSiren:
    procedures, depots, cessions, radiations = [], [], [], []
    for raw in brutes:
        famille = raw.get("familleavis")
        if famille == "collective":
            procedures.append(lire_procedure(raw))
        elif famille == "dpc" and (d := lire_depot(raw, siren)):
            depots.append(d)
        elif famille == "vente":
            cessions.extend(lire_cession(raw))
        elif famille == "radiation":
            radiations.append(Radiation(siren=siren, date_parution=raw.get("dateparution", "")))
    return AnnoncesSiren(tuple(procedures), tuple(depots), tuple(cessions), tuple(radiations))


# --- Appels réseau (mis en cache 24 h) --------------------------------------------------------------------
def _exporter(where: str) -> list[dict[str, Any]]:
    data = get_json(BODACC_EXPORT_URL, params={"where": where})
    if not isinstance(data, list):
        raise ValueError(f"Réponse BODACC inattendue : {str(data)[:200]}")
    return data


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def cessions_dans_la_rue(rue: str, code_postal: str, jeton: int = 0) -> list[Cession]:
    """Ventes de fonds publiées pour un établissement de cette rue (le filtre au numéro se fait ensuite)."""
    rue_propre = _GUILLEMETS_RE.sub("", rue or "").strip()
    if not rue_propre or not re.fullmatch(r"\d{5}", code_postal or ""):
        return []
    where = (f'familleavis="vente" AND search(listeetablissements, "{rue_propre}") '
             f'AND search(listeetablissements, "{code_postal}")')
    return [c for raw in _exporter(where) for c in lire_cession(raw)]


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def annonces_siren(siren: str, jeton: int = 0) -> AnnoncesSiren:
    """Procédures, dépôts de comptes, ventes et radiations publiés pour un SIREN."""
    if not re.fullmatch(r"\d{9}", siren or ""):
        return AnnoncesSiren((), (), (), ())
    return trier_annonces(siren, _exporter(f'registre="{siren}"'))
