"""Pappers (facultatif) : historique des comptes annuels d'un SIREN, avec l'option de confidentialité.

Sans clé PAPPERS_API_KEY (secrets Streamlit ou variable d'environnement), le module n'appelle jamais Pappers :
le dossier se contente du dernier exercice publié (API Recherche d'entreprises) et du statut de dépôt de chaque
exercice lu au BODACC C. Une seule requête par exploitant (fiche entreprise), mise en cache 24 h pour économiser
les crédits.

Les noms de champs suivent la réponse de l'API v2 « /entreprise » ; la documentation de Pappers n'étant pas
lisible automatiquement, la lecture est tolérante (champ absent = donnée inconnue, jamais une erreur).
"""
import os
import re
from dataclasses import dataclass
from typing import Any

import requests
import streamlit as st

from http_client import RessourceIntrouvable, SourceIndisponible, get_json

PAPPERS_ENTREPRISE_URL = "https://api.pappers.fr/v2/entreprise"
CACHE_TTL_S = 86_400
MESSAGES_HTTP = {
    401: "La clé Pappers est refusée : vérifiez PAPPERS_API_KEY.",
    402: "Le compte Pappers n'a plus de crédits.",
    403: "Le compte Pappers n'a plus de crédits ou n'a pas accès à cette donnée.",
}


@dataclass(frozen=True)
class ExercicePappers:
    annee: str
    chiffre_affaires: float | None
    resultat: float | None
    effectif: int | None
    confidentiel: bool | None      # None : Pappers ne le précise pas


@dataclass(frozen=True)
class ComptesPappers:
    exercices: tuple[ExercicePappers, ...]
    erreur: str = ""


def cle_api(secrets: Any = None) -> str:
    """Clé Pappers : secrets Streamlit d'abord, variable d'environnement ensuite ; vide si absente."""
    try:
        source = secrets if secrets is not None else st.secrets
        if source and source.get("PAPPERS_API_KEY"):
            return str(source["PAPPERS_API_KEY"]).strip()
    except Exception:  # noqa: BLE001 — sans fichier secrets.toml, Streamlit lève sa propre erreur : cas normal en local
        pass
    return os.environ.get("PAPPERS_API_KEY", "").strip()


def _nombre(valeur: Any) -> float | None:
    try:
        return float(valeur) if valeur not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _confidentialite(compte: dict[str, Any]) -> bool | None:
    if isinstance(compte.get("comptes_confidentiels"), bool):
        return compte["comptes_confidentiels"]
    texte = " ".join(str(compte.get(k) or "") for k in ("confidentialite", "type_comptes", "libelle")).lower()
    if "confidenti" in texte:
        return True
    return False if "public" in texte else None


def lire_entreprise(reponse: dict[str, Any]) -> ComptesPappers:
    """Réponse /entreprise → exercices (chiffre d'affaires, résultat, effectif, confidentialité)."""
    confid: dict[str, bool | None] = {}
    for compte in reponse.get("comptes") or []:
        annee = str(compte.get("annee_cloture") or compte.get("date_cloture") or "")[:4]
        if re.fullmatch(r"\d{4}", annee):
            confid[annee] = _confidentialite(compte)
    exercices = {}
    for f in reponse.get("finances") or []:
        annee = str(f.get("annee") or f.get("date_de_cloture_exercice") or "")[:4]
        if not re.fullmatch(r"\d{4}", annee):
            continue
        effectif = _nombre(f.get("effectif"))
        exercices[annee] = ExercicePappers(annee, _nombre(f.get("chiffre_affaires")), _nombre(f.get("resultat")),
                                           int(effectif) if effectif is not None else None, confid.get(annee))
    for annee, c in confid.items():
        exercices.setdefault(annee, ExercicePappers(annee, None, None, None, c))
    return ComptesPappers(tuple(sorted(exercices.values(), key=lambda e: e.annee)))


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def comptes(siren: str, cle: str, jeton: int = 0) -> ComptesPappers:
    """Comptes d'un SIREN chez Pappers ; une erreur (clé, crédits, réseau) est rendue en clair, sans planter."""
    if not cle or not re.fullmatch(r"\d{9}", siren or ""):
        return ComptesPappers(())
    try:
        return lire_entreprise(get_json(PAPPERS_ENTREPRISE_URL, params={"api_token": cle, "siren": siren}))
    except requests.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else 0
        # Le message d'origine contient l'URL avec la clé : on ne le reprend jamais
        return ComptesPappers((), MESSAGES_HTTP.get(code, f"Pappers a refusé la demande (HTTP {code})."))
    except RessourceIntrouvable:
        return ComptesPappers((), "Pappers ne connaît pas ce SIREN.")
    except SourceIndisponible:
        return ComptesPappers((), "Pappers ne répond pas pour le moment.")
