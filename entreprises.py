"""Enrichissement par l'API Recherche d'entreprises (INSEE / RNE), avec cache local."""
import json
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from config import ENTREPRISES_PAUSE_S, ENTREPRISES_URL
from http_client import SourceIndisponible, get_json

log = logging.getLogger(__name__)
LOT_ENREGISTRE = 50        # fiches entre deux enregistrements du cache
ENTREPRISES_PARALLELE = 4  # requêtes simultanées ; la cadence globale reste celle de ENTREPRISES_PAUSE_S


@dataclass(frozen=True)
class FicheEntreprise:
    siren: str
    naf: str = ""
    etat: str = ""
    date_creation: str = ""
    enseignes: str = ""
    adresse: str = ""
    latitude: float | None = None
    longitude: float | None = None


def _to_fiche(siren: str, result: dict[str, Any]) -> FicheEntreprise:
    siege = result.get("siege") or {}
    enseignes = [e for e in (siege.get("liste_enseignes") or []) if e and "NON-DIFFUSIBLE" not in e]

    def coord(key: str) -> float | None:
        try:
            return float(siege[key])
        except (KeyError, TypeError, ValueError):
            return None

    return FicheEntreprise(
        siren=siren,
        naf=siege.get("activite_principale") or "",
        etat={"A": "Active", "C": "Cessée"}.get(result.get("etat_administratif", ""), ""),
        date_creation=result.get("date_creation") or "",
        enseignes=", ".join(enseignes) or (siege.get("nom_commercial") or ""),
        adresse=siege.get("adresse") or "",
        latitude=coord("latitude"),
        longitude=coord("longitude"),
    )


def fetch_fiche(siren: str) -> FicheEntreprise:
    data = get_json(ENTREPRISES_URL, params={"q": siren, "minimal": "true", "include": "siege", "per_page": "1"})
    match = [r for r in data.get("results", []) if r.get("siren") == siren]
    return _to_fiche(siren, match[0]) if match else FicheEntreprise(siren=siren)


class Cadence:
    """Espace d'au moins `intervalle` secondes les départs de requêtes, tous fils confondus."""

    def __init__(self, intervalle: float) -> None:
        self._intervalle = intervalle
        self._prochain = 0.0
        self._verrou = threading.Lock()

    def attendre(self) -> None:
        with self._verrou:
            maintenant = time.monotonic()
            depart = max(maintenant, self._prochain)
            self._prochain = depart + self._intervalle
        time.sleep(max(0.0, depart - maintenant))


def _interroger(siren: str, cadence: Cadence) -> FicheEntreprise | SourceIndisponible:
    """Fiche ou erreur, renvoyée plutôt que journalisée : le journal s'écrit dans le fil principal (Streamlit)."""
    cadence.attendre()
    try:
        return fetch_fiche(siren)
    except SourceIndisponible as exc:
        return exc


def _enregistrer(cache_path: Path, cache: dict[str, dict[str, Any]], fiches: dict[str, FicheEntreprise]) -> None:
    """Écrit le cache d'un bloc (fichier temporaire puis renommage) : jamais de fichier à moitié écrit."""
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    temporaire = cache_path.with_name(f"{cache_path.name}.{threading.get_ident()}.tmp")
    temporaire.write_text(json.dumps({**cache, **{s: asdict(f) for s, f in fiches.items()}}, ensure_ascii=False),
                          encoding="utf-8")
    temporaire.replace(cache_path)


def fetch_fiches(sirens: set[str], cache_path: Path) -> dict[str, FicheEntreprise]:
    """Fiches de chaque SIREN ; les fiches déjà connues sont relues depuis le cache, les autres interrogées
    en parallèle à la cadence permise par l'API."""
    cache: dict[str, dict[str, Any]] = {}
    if cache_path.exists():
        try:
            cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            log.warning("Cache illisible, il sera reconstruit : %s", cache_path)
    fiches = {s: FicheEntreprise(**v) for s, v in cache.items() if s in sirens}
    manquants = sorted(s for s in sirens if s and s not in fiches)
    log.info("Entreprises : %d en cache, %d à interroger", len(fiches), len(manquants))
    cadence = Cadence(ENTREPRISES_PAUSE_S)
    pool = ThreadPoolExecutor(max_workers=ENTREPRISES_PARALLELE)
    try:
        reponses = pool.map(lambda s: _interroger(s, cadence), manquants)
        for i, (siren, reponse) in enumerate(zip(manquants, reponses), 1):
            if isinstance(reponse, SourceIndisponible):
                log.warning("SIREN %s non enrichi : %s", siren, reponse)
            else:
                fiches[siren] = reponse
            if i % LOT_ENREGISTRE == 0:
                _enregistrer(cache_path, cache, fiches)
                log.info("  %d/%d…", i, len(manquants))
    finally:
        # Recherche interrompue (erreur, visiteur qui change de page) : on garde l'acquis, on annule le reste
        pool.shutdown(wait=True, cancel_futures=True)
        _enregistrer(cache_path, cache, fiches)
    return fiches
