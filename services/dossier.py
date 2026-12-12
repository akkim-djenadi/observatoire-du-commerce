"""Assemblage du « Dossier Local Commercial » à partir des données déjà téléchargées (fonction pure, testable)."""
from dataclasses import dataclass
from datetime import date

from services.bodacc_client import AnnoncesSiren, Cession
from services.indicateurs import Exercice, Indicateurs, Richesse, calculer, comptes_exploitant, richesse
from services.pappers_client import ComptesPappers
from services.reconciliation import (
    CessionLocal, Exploitant, Procedure, Vacance, Verification, cessions_du_local, chronologie,
    procedures_du_local, vacances,
)
from services.sirene_client import Etablissement


@dataclass(frozen=True)
class Dossier:
    cle: str
    exploitants: tuple[Exploitant, ...]
    vacances: tuple[Vacance, ...]
    cessions: tuple[CessionLocal, ...]
    procedures: tuple[Procedure, ...]
    exercices: tuple[Exercice, ...]
    indicateurs: Indicateurs
    richesse: Richesse
    erreurs_pappers: tuple[str, ...]


def construire(cle: str | tuple[str, ...], etabs: list[Etablissement], cessions_rue: list[Cession],
               annonces: dict[str, AnnoncesSiren], pappers: dict[str, ComptesPappers],
               verifications: dict[str, Verification], aujourdhui: date) -> Dossier:
    """Croise registre, BODACC et (si disponible) Pappers pour les établissements retenus d'un local.

    `cle` : clé du local, ou ses clés s'il fait l'angle de deux rues (« 1|RUE DE L'AIGUILLERIE », « 7|RUE DE LA LOGE »).
    """
    vides = AnnoncesSiren((), (), (), ())
    cessions_siren = [c for a in annonces.values() for c in a.cessions]
    radiations = [r for a in annonces.values() for r in a.radiations]
    exploitants = chronologie(etabs, cessions_rue + cessions_siren, radiations, verifications)
    periodes_vides = vacances(exploitants, aujourdhui)
    cessions = cessions_du_local(cle, cessions_rue, cessions_siren, exploitants)
    procedures: list[Procedure] = []
    exercices: list[Exercice] = []
    vus: set[str] = set()
    for x in exploitants:
        a = annonces.get(x.etab.siren, vides)
        if x.etab.siren not in vus:            # une société deux fois dans le local : ses procédures une fois
            procedures.extend(procedures_du_local(x, list(a.procedures), aujourdhui))
            vus.add(x.etab.siren)
        exercices.extend(comptes_exploitant(x, list(a.depots), pappers.get(x.etab.siren), aujourdhui))
    procedures.sort(key=lambda p: p.debut)
    return Dossier(
        cle=cle if isinstance(cle, str) else " + ".join(cle), exploitants=tuple(exploitants), vacances=tuple(periodes_vides), cessions=tuple(cessions),
        procedures=tuple(procedures), exercices=tuple(exercices),
        indicateurs=calculer(exploitants, periodes_vides, procedures, aujourdhui),
        richesse=richesse(exploitants, cessions, exercices, procedures),
        erreurs_pappers=tuple(sorted({p.erreur for p in pappers.values() if p.erreur})),
    )
