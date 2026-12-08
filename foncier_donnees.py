"""Données du diagnostic foncier : locaux des personnes morales (DGFiP) et sections cadastrales (Etalab).

Le fichier national des locaux des personnes morales pèse 200 Mo : on n'en lit que les blocs de la commune
(lecture par plages HTTP, sans téléchargement complet), puis on garde l'extrait dans data/foncier/.
L'extraction prend une à deux minutes ; à relancer une fois par an, quand la DGFiP publie un nouveau millésime :

    python3 foncier_donnees.py 34172
"""
import gzip
import io
import json
import logging
import sys
from datetime import date
from pathlib import Path

import pandas as pd
import pyarrow.compute as pc
import pyarrow.parquet as pq
import requests

import etablissements
from adresses import cle_adresse, est_voie_nommee
from config import DOMICILIATION_RE, HTTP_TIMEOUT_S, NAF_COMMERCE, USER_AGENT

log = logging.getLogger(__name__)
ICI = Path(__file__).resolve().parent
DOSSIER = ICI / "data" / "foncier"
URL_LOCAUX = ("https://static.data.gouv.fr/resources/fichiers-des-locaux-et-des-parcelles-des-personnes-morales-"
              "version-unifiee/20261117-165458/locaux-personnes-morales-latest.parquet")
URL_SECTIONS = ("https://cadastre.data.gouv.fr/data/etalab-cadastre/latest/geojson/communes/{dep}/{insee}/"
                "cadastre-{insee}-sections.json.gz")
COLONNES = ["millesime", "code_insee", "section", "numero_parcelle", "numero_voirie", "indice_de_repetition",
            "nature_voie", "nom_voie", "niveau", "numero_siren", "code_droit_libelle", "groupe_personne_libelle",
            "denomination", "forme_juridique", "forme_juridique_libelle", "forme_juridique_abregee"]
NIVEAU_COMMERCE = 0      # rez-de-chaussée : le fichier ne dit pas si un local est commercial, l'étage aide


class FichierHTTP(io.RawIOBase):
    """Fichier distant lu par plages d'octets : seules les parties demandées sont transférées."""

    def __init__(self, url: str) -> None:
        self.url, self.pos, self.lus = url, 0, 0
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        tete = self.session.head(url, allow_redirects=True, timeout=HTTP_TIMEOUT_S)
        tete.raise_for_status()
        self.taille = int(tete.headers["Content-Length"])

    def readable(self) -> bool:
        return True

    def seekable(self) -> bool:
        return True

    def tell(self) -> int:
        return self.pos

    def seek(self, decalage: int, origine: int = 0) -> int:
        self.pos = {0: decalage, 1: self.pos + decalage, 2: self.taille + decalage}[origine]
        return self.pos

    def read(self, n: int = -1) -> bytes:
        if n < 0:
            n = self.taille - self.pos
        if n == 0 or self.pos >= self.taille:
            return b""
        fin = min(self.pos + n, self.taille) - 1
        for essai in range(3):
            try:
                r = self.session.get(self.url, headers={"Range": f"bytes={self.pos}-{fin}"}, timeout=HTTP_TIMEOUT_S)
                r.raise_for_status()
                break
            except requests.RequestException:
                if essai == 2:
                    raise
        self.pos += len(r.content)
        self.lus += len(r.content)
        return r.content

    def readinto(self, tampon) -> int:
        donnees = self.read(len(tampon))
        tampon[:len(donnees)] = donnees
        return len(donnees)


def groupes_de_la_commune(metadonnees, index_colonne: int, code_insee: str) -> list[int]:
    """Blocs du fichier Parquet qui peuvent contenir la commune (d'après les min/max de code_insee)."""
    groupes = []
    for i in range(metadonnees.num_row_groups):
        stats = metadonnees.row_group(i).column(index_colonne).statistics
        if stats is None or not stats.has_min_max or stats.min <= code_insee <= stats.max:
            groupes.append(i)
    return groupes


def extraire_locaux(code_insee: str, url: str = URL_LOCAUX) -> pd.DataFrame:
    """Locaux en rez-de-chaussée détenus par des personnes morales dans la commune (dernier millésime)."""
    fichier = pq.ParquetFile(FichierHTTP(url))
    index = fichier.schema_arrow.get_field_index("code_insee")
    groupes = groupes_de_la_commune(fichier.metadata, index, code_insee)
    log.info("Locaux des personnes morales : %d blocs à lire sur %d", len(groupes), fichier.metadata.num_row_groups)
    table = fichier.read_row_groups(groupes, columns=COLONNES)
    table = table.filter(pc.and_(pc.equal(table["code_insee"], code_insee), pc.equal(table["niveau"], NIVEAU_COMMERCE)))
    return table.to_pandas()


def telecharger_sections(code_insee: str) -> dict:
    dep = code_insee[:3] if code_insee.startswith("97") else code_insee[:2]
    r = requests.get(URL_SECTIONS.format(dep=dep, insee=code_insee), headers={"User-Agent": USER_AGENT},
                     timeout=HTTP_TIMEOUT_S)
    r.raise_for_status()
    return json.loads(gzip.decompress(r.content))


def fichier_locaux(code_insee: str) -> Path:
    return DOSSIER / f"locaux_pm_rdc_{code_insee}.parquet"


def fichier_sections(code_insee: str) -> Path:
    return DOSSIER / f"sections_{code_insee}.json.gz"


def preparer(code_insee: str) -> None:
    DOSSIER.mkdir(parents=True, exist_ok=True)
    locaux = extraire_locaux(code_insee)
    locaux.to_parquet(fichier_locaux(code_insee), index=False)
    log.info("%d locaux en rez-de-chaussée enregistrés : %s", len(locaux), fichier_locaux(code_insee))
    fichier_sections(code_insee).write_bytes(gzip.compress(json.dumps(telecharger_sections(code_insee)).encode()))
    log.info("Sections cadastrales enregistrées : %s", fichier_sections(code_insee))


def fichier_commerces(code_insee: str) -> Path:
    return DOSSIER / f"commerces_{code_insee}.parquet"


def commerces_actifs(stock: list[etablissements.Etablissement]) -> pd.DataFrame:
    """Commerces actifs à une adresse exploitable (ni domiciliation, ni voie sans nom)."""
    actifs = [e for e in stock if e.actif]
    domiciliations = etablissements.adresses_de_domiciliation(actifs)
    lignes = [{"numero": e.numero, "voie": e.voie, "latitude": e.latitude, "longitude": e.longitude, "zone": ""}
              for e in actifs
              if cle_adresse(e.numero, e.voie) not in domiciliations and not DOMICILIATION_RE.search(e.adresse)
              and est_voie_nommee(e.voie)]
    return pd.DataFrame(lignes, columns=["numero", "voie", "latitude", "longitude", "zone"])


def preparer_ville(code_insee: str) -> None:
    """Commerces actifs (Sirene) et locaux des personnes morales d'une commune : une minute environ."""
    DOSSIER.mkdir(parents=True, exist_ok=True)
    commerces = commerces_actifs(etablissements.collecter(code_insee, NAF_COMMERCE, date.today()))
    log.info("%d commerces actifs retenus", len(commerces))
    preparer(code_insee)
    commerces.to_parquet(fichier_commerces(code_insee), index=False)   # en dernier : marque la ville comme prête


def ville_prete(code_insee: str) -> bool:
    return fichier_commerces(code_insee).exists() and fichier_locaux(code_insee).exists()


def charger_commerces(code_insee: str) -> pd.DataFrame:
    return pd.read_parquet(fichier_commerces(code_insee))


def charger_locaux(code_insee: str) -> pd.DataFrame:
    chemin = fichier_locaux(code_insee)
    if not chemin.exists():
        raise FileNotFoundError(f"Données foncières absentes pour {code_insee} : lancez python3 foncier_donnees.py {code_insee}")
    return pd.read_parquet(chemin)


# --- Sections cadastrales : dans quelle section tombe un point ? ------------------------------------------------

Anneau = list[tuple[float, float]]


def charger_sections(code_insee: str) -> list[tuple[str, list[Anneau], tuple[float, float, float, float]]]:
    """(code, anneaux extérieurs, boîte englobante) de chaque section ; liste vide si le fichier manque."""
    chemin = fichier_sections(code_insee)
    if not chemin.exists():
        return []
    return sections_depuis_geojson(json.loads(gzip.decompress(chemin.read_bytes())))


def sections_depuis_geojson(geojson: dict) -> list[tuple[str, list[Anneau], tuple[float, float, float, float]]]:
    sections = []
    for f in geojson.get("features", []):
        g = f["geometry"]
        polygones = g["coordinates"] if g["type"] == "MultiPolygon" else [g["coordinates"]]
        anneaux = [[(x, y) for x, y in poly[0]] for poly in polygones]
        xs = [x for a in anneaux for x, _ in a]
        ys = [y for a in anneaux for _, y in a]
        sections.append((f["properties"]["code"], anneaux, (min(xs), min(ys), max(xs), max(ys))))
    return sections


def _dans_anneau(x: float, y: float, anneau: Anneau) -> bool:
    """Lancer de rayon : le point est dedans si une demi-droite horizontale coupe le contour un nombre impair de fois."""
    dedans = False
    for (x1, y1), (x2, y2) in zip(anneau, anneau[1:] + anneau[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            dedans = not dedans
    return dedans


def section_du_point(lat: float, lon: float, sections) -> str | None:
    for code, anneaux, (xmin, ymin, xmax, ymax) in sections:
        if xmin <= lon <= xmax and ymin <= lat <= ymax and any(_dans_anneau(lon, lat, a) for a in anneaux):
            return code
    return None


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    preparer(sys.argv[1] if len(sys.argv) > 1 else "34172")
