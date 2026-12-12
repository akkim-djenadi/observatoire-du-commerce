"""Clé d'un local physique (« 11B|RUE DE LA LOGE »), commune aux trois sources (BAN, Sirene, BODACC).

Sirene écrit « 11 B RUE DE LA LOGE », la BAN « 11bis Rue de la Loge », le BODACC « 11 Bis » + « Rue » + « de la
Loge » : on ramène tout au numéro, à son indice (B, T, Q) et à la voie normalisée d'adresses.normaliser_voie.
Le « 11 bis » reste distinct du « 11 » : ce sont souvent deux immeubles.
"""
import re

from adresses import _NUMERO_VOIE, normaliser_voie, sans_accents

_INDICES = {"B": "B", "BIS": "B", "T": "T", "TER": "T", "Q": "Q", "QUATER": "Q", "C": "C", "A": "A"}
_NUMERO_RE = re.compile(r"^\s*(\d+)\s*(BIS|TER|QUATER|[ABCTQ])?\b", re.I)
# « 1 Rue de l'Aiguillerie et 7 Rue de La Loge » : un fonds d'angle publié sous ses deux adresses
_CODE_POSTAL_RE = re.compile(r"\b\d{5}\b.*$")
_ET_RE = re.compile(r"\s+(?:et|&)\s+(?=\d)", re.I)


def numero_et_indice(numero: str) -> tuple[str, str]:
    """« 11bis » → (« 11 », « B ») ; « 7 » → (« 7 », « ») ; « » → (« », « »)."""
    m = _NUMERO_RE.match(sans_accents(numero or "").upper())
    if not m:
        return "", ""
    return m.group(1), _INDICES.get((m.group(2) or "").upper(), "")


def cle(numero: str, voie: str) -> str:
    """Clé « 11B|RUE DE LA LOGE » ; sans numéro : « |RUE DE LA LOGE » (rattachement à la rue seulement)."""
    n, indice = numero_et_indice(numero)
    return f"{n}{indice}|{voie}"


def cle_texte(adresse: str) -> str:
    """Clé d'une adresse en texte libre : « 11 B RUE DE LA LOGE 34000 MONTPELLIER » → « 11B|RUE DE LA LOGE »."""
    texte = sans_accents(adresse or "").upper().replace(",", " ").strip()
    # Le numéro est celui qui précède la voie retenue (la dernière de l'adresse, comme normaliser_voie) :
    # « 1 RUE DU PILA SAINT GELY 71 RUE DE L'AIGUILLERIE » est au 71, « BAT A 7 RUE DE LA LOGE » au 7.
    occurrences = list(_NUMERO_VOIE.finditer(_CODE_POSTAL_RE.sub("", texte)))
    return cle(occurrences[-1].group(0) if occurrences else "", normaliser_voie(texte))


def cles_multiples(adresse: str) -> list[str]:
    """Toutes les clés d'une adresse qui en enchaîne plusieurs (local d'angle) ; une seule sinon."""
    morceaux = [m for m in _ET_RE.split(adresse or "") if m.strip()]
    vues: list[str] = []
    for morceau in morceaux or [adresse or ""]:
        k = cle_texte(morceau)
        if k.split("|", 1)[1] and k not in vues:
            vues.append(k)
    return vues


def numero_de_cle(k: str) -> str:
    return k.split("|", 1)[0]


def voie_de_cle(k: str) -> str:
    return k.split("|", 1)[1] if "|" in k else ""
