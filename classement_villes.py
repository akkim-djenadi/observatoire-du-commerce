"""Classement des villes par défaillances pour 10 000 habitants, du pire au meilleur élève, avec la médiane.

Les chiffres sont ceux de prospection.chiffres (12 derniers mois complets, BODACC) : liquidations, redressements et
sauvegardes ouverts dans la commune, toutes activités. Chaque commune est gardée en cache pour le mois.
"""
import json
import statistics
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import pandas as pd

import comparaison as C
import prospection as P
from http_client import get_json

# Les 31 villes du classement de référence (nom affiché → code INSEE)
VILLES_DEFAUT = {
    "Lyon": "69123", "Bordeaux": "33063", "Grenoble": "38185", "Avignon": "84007", "Valence": "26362",
    "Lille": "59350", "Chambéry": "73065", "Clermont-Ferrand": "63113", "Perpignan": "66136", "Cannes": "06029",
    "La Rochelle": "17300", "Carcassonne": "11069", "Montauban": "82121", "Montpellier": "34172",
    "Béziers": "34032", "Aix-en-Provence": "13001", "Nice": "06088", "Antibes": "06004", "Marseille": "13055",
    "Hyères": "83069", "Saint-Étienne": "42218", "Nantes": "44109", "Nîmes": "30189", "Annecy": "74010",
    "Narbonne": "11262", "Bayonne": "64102", "Toulon": "83137", "Pau": "64445", "Toulouse": "31555",
    "Ajaccio": "2A004", "Rennes": "35238",
}
REFERENCE = "Montpellier"
EN_AVANT_DEFAUT = "Grenoble"
COL_TAUX = "Pour 10 000 habitants"
COL_EVOLUTION = "Évolution sur un an (%)"
PARALLELE = 4
CACHE = Path(__file__).resolve().parent / "cache" / "classement"


def commune(code_insee: str) -> C.Commune:
    """Nom, population et codes postaux d'une commune (API Découpage administratif)."""
    r = get_json(f"{C.COMMUNES_URL}/{code_insee}", {"fields": C.CHAMPS_COMMUNE})
    if not r:
        raise ValueError(f"Commune introuvable : {code_insee}")
    return C._commune(r)


def chiffres_du_mois(c: C.Commune, aujourd_hui: date) -> P.ChiffresProcedures:
    """prospection.chiffres, gardé sur disque pour le mois (les 12 mois complets ne bougent plus)."""
    _, _, fin = P.periode(aujourd_hui)
    fichier = CACHE / f"{c.code_insee}_{fin:%Y-%m}.json"
    if fichier.exists():
        return P._depuis_json(json.loads(fichier.read_text(encoding="utf-8")))
    ch = P.chiffres(c, aujourd_hui)
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_text(json.dumps(P._vers_json(ch), ensure_ascii=False), encoding="utf-8")
    return ch


def charger(codes: list[str], aujourd_hui: date) -> list[P.ChiffresProcedures]:
    """Communes puis chiffres, en parallèle, déjà classés."""
    with ThreadPoolExecutor(max_workers=PARALLELE) as pool:
        communes = list(pool.map(commune, codes))
        return classer(list(pool.map(lambda c: chiffres_du_mois(c, aujourd_hui), communes)))


def _taux_exact(ch: P.ChiffresProcedures) -> float | None:
    pop = ch.commune.population
    return ch.defaillances * C.PAR_HABITANTS / pop if pop else None


def classer(tous: list[P.ChiffresProcedures]) -> list[P.ChiffresProcedures]:
    """Du pire au meilleur, sur le taux non arrondi (départage les ex æquo à 0,1 près) ; une commune sans population
    connue va en fin de classement."""
    return sorted(tous, key=lambda ch: (_taux_exact(ch) is None, -(_taux_exact(ch) or 0), ch.commune.nom))


def mediane_hors(tous: list[P.ChiffresProcedures], code_reference: str) -> float | None:
    """Médiane des autres villes : la ville de référence leur est comparée, elle ne pèse pas dans la médiane."""
    valeurs = [ch.pour_10000 for ch in tous if ch.pour_10000 is not None and ch.commune.code_insee != code_reference]
    return round(statistics.median(valeurs), 1) if valeurs else None


def rang(tous: list[P.ChiffresProcedures], code_insee: str) -> int | None:
    return next((i for i, ch in enumerate(tous, 1) if ch.commune.code_insee == code_insee), None)


def tableau(tous: list[P.ChiffresProcedures]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Rang": i, "Ville": ch.commune.nom, "Département": ch.commune.departement,
        "Habitants": ch.commune.population, COL_TAUX: ch.pour_10000, "Défaillances": ch.defaillances,
        "Liquidations": ch.actuel["liquidations"], "Redressements": ch.actuel["redressements"],
        "Sauvegardes": ch.actuel["sauvegardes"], COL_EVOLUTION: ch.evolution("defaillances"),
    } for i, ch in enumerate(tous, 1)])


def legende(tous: list[P.ChiffresProcedures], mediane: float | None, nb_autres: int, reference: str,
            en_avant: str | None) -> str:
    periode = tous[0].periode_texte if tous else ""
    couleurs = []
    if en_avant:
        couleurs.append(f"En rouge : {en_avant}")
    if reference:
        couleurs.append(f"{'en' if couleurs else 'En'} orange : {reference}, ville de référence du projet")
    texte = (f"Procédures collectives (liquidations, redressements, sauvegardes) pour 10 000 habitants, {periode}. "
             "Toutes activités de la commune, d'après les annonces officielles du BODACC.")
    if mediane is not None:
        texte += f" Médiane des {nb_autres} autres villes : {P._d(mediane)}."
    return texte + (" " + " ; ".join(couleurs) + "." if couleurs else "")
