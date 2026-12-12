"""Comptes par exercice et indicateurs de vitalité d'un local (durées, vacance, rotation, score de stabilité).

Le score de stabilité (sur 100) suit la méthode de l'indice de vitalité : bornes fixes et publiées, composante
manquante retirée et poids restants recalculés. Il décrit le passé du local, pas sa valeur.
"""
from dataclasses import dataclass
from datetime import date
from statistics import mean

from services.bodacc_client import DepotComptes
from services.pappers_client import ComptesPappers
from services.reconciliation import CessionLocal, Exploitant, Procedure, Vacance

PREMIER_EXERCICE_SUIVI = 2008          # les dépôts de comptes au BODACC en ligne commencent en 2008
DELAI_PUBLICATION_MOIS = 9             # comptes approuvés en 6 mois, déposés en 1, publiés ensuite
STATUT_PUBLIE = "Comptes publiés"
STATUT_CONFIDENTIEL = "Déposés sous confidentialité"
STATUT_ABSENT = "Aucun dépôt publié"
STATUT_ATTENTE = "Dépôt pas encore publié"
STATUT_EI = "Entreprise individuelle : pas de dépôt obligatoire"

# (poids, valeur pour 0 point, valeur pour 100 points)
COMPOSANTES_STABILITE = {
    "duree": (0.50, 0.0, 10.0),            # durée moyenne d'occupation, en années
    "sinistralite": (0.25, 1.0, 0.0),      # procédures collectives par exploitant
    "vacance": (0.25, 0.25, 0.0),          # part du temps sans exploitant connu
}
LIBELLES_COMPOSANTES = {
    "duree": "Durée moyenne d'occupation",
    "sinistralite": "Procédures collectives par exploitant",
    "vacance": "Part du temps sans exploitant",
}


@dataclass(frozen=True)
class Exercice:
    siren: str
    annee: str
    statut: str
    chiffre_affaires: float | None
    resultat: float | None
    effectif: int | None
    source: str


def exercices_suivis(x: Exploitant, aujourdhui: date) -> list[str]:
    """Exercices clos pendant l'exploitation du local (à partir de 2008)."""
    debut = max(int((x.debut or "0")[:4] or 0), PREMIER_EXERCICE_SUIVI)
    fin = int(x.fin[:4]) if x.fin else aujourdhui.year - 1
    return [str(a) for a in range(debut, min(fin, aujourdhui.year - 1) + 1)]


def _cloture_recente(annee: str, aujourdhui: date) -> bool:
    mois_ecoules = (aujourdhui.year - int(annee) - 1) * 12 + aujourdhui.month   # depuis le 31/12 de l'exercice
    return mois_ecoules < DELAI_PUBLICATION_MOIS


def comptes_exploitant(x: Exploitant, depots: list[DepotComptes], pappers: ComptesPappers | None,
                       aujourdhui: date) -> list[Exercice]:
    """Un exercice par année d'exploitation : statut de dépôt (BODACC C ou Pappers) et chiffres publiés."""
    e = x.etab
    if e.entreprise_individuelle:
        return [Exercice(e.siren, a, STATUT_EI, None, None, None, "") for a in exercices_suivis(x, aujourdhui)]
    par_annee = {d.exercice: d for d in sorted(depots, key=lambda d: d.date_parution)}
    chiffres = {ex.annee: ex for ex in (pappers.exercices if pappers else ())}
    lignes = []
    for annee in exercices_suivis(x, aujourdhui):
        depot, p = par_annee.get(annee), chiffres.get(annee)
        ca = p.chiffre_affaires if p else None
        resultat = p.resultat if p else None
        if annee == e.annee_finances and ca is None:
            ca, resultat = e.ca, e.resultat_net
        if (p and p.confidentiel) or (depot and depot.confidentiel):
            statut, source = STATUT_CONFIDENTIEL, "BODACC C" if depot and depot.confidentiel else "Pappers"
        elif depot or ca is not None or (p and p.confidentiel is False):
            statut, source = STATUT_PUBLIE, "BODACC C" if depot else ("Pappers" if p else "Recherche d'entreprises")
        elif _cloture_recente(annee, aujourdhui):
            statut, source = STATUT_ATTENTE, ""
        else:
            statut, source = STATUT_ABSENT, "BODACC C"
        lignes.append(Exercice(e.siren, annee, statut, ca, resultat, p.effectif if p else None, source))
    return lignes


@dataclass(frozen=True)
class Indicateurs:
    nb_exploitants: int
    duree_moyenne_ans: float | None
    duree_estimee: bool            # au moins une durée repose sur une date de fin estimée
    vacance_moyenne_mois: float | None
    vacance_estimee: bool
    part_vacance: float | None     # part du temps observé sans exploitant connu
    rotation_par_decennie: float | None
    nb_procedures: int
    stabilite: float | None
    composantes: dict[str, float]  # composantes réellement utilisées (sur 100)


def _note(valeur: float, zero: float, cent: float) -> float:
    return max(0.0, min(100.0, (valeur - zero) / (cent - zero) * 100))


def score_stabilite(mesures: dict[str, float | None]) -> tuple[float | None, dict[str, float]]:
    """Score sur 100 ; une mesure absente est retirée et les poids restants recalculés."""
    notes = {k: _note(v, *COMPOSANTES_STABILITE[k][1:]) for k, v in mesures.items() if v is not None}
    poids = {k: COMPOSANTES_STABILITE[k][0] for k in notes}
    total = sum(poids.values())
    if not total:
        return None, {}
    return round(sum(notes[k] * poids[k] for k in notes) / total, 1), {k: round(n, 1) for k, n in notes.items()}


def calculer(exploitants: list[Exploitant], periodes_vides: list[Vacance], procedures: list[Procedure],
             aujourdhui: date) -> Indicateurs:
    durees = [(d, x.fin_estimee) for x in exploitants if (d := x.duree_jours(aujourdhui)) is not None]
    debuts = sorted(x.debut for x in exploitants if x.debut)
    debut_observe = date.fromisoformat(debuts[0]) if debuts else None
    duree_observee = (aujourdhui - debut_observe).days if debut_observe else 0
    jours_vides = sum(v.jours for v in periodes_vides)
    duree_moy = mean(d for d, _ in durees) / 365.25 if durees else None
    part_vacance = jours_vides / duree_observee if duree_observee > 0 and len(exploitants) > 1 else None
    sinistralite = len(procedures) / len(exploitants) if exploitants else None
    stabilite, composantes = score_stabilite({"duree": duree_moy, "sinistralite": sinistralite,
                                              "vacance": part_vacance})
    return Indicateurs(
        nb_exploitants=len(exploitants),
        duree_moyenne_ans=round(duree_moy, 1) if duree_moy is not None else None,
        duree_estimee=any(est for _, est in durees),
        vacance_moyenne_mois=round(mean(v.jours for v in periodes_vides) / 30.44, 1) if periodes_vides else None,
        vacance_estimee=any(v.estimee for v in periodes_vides),
        part_vacance=round(part_vacance, 3) if part_vacance is not None else None,
        rotation_par_decennie=(round(len(exploitants) / (duree_observee / 3652.5), 1)
                               if duree_observee >= 365 else None),
        nb_procedures=len(procedures), stabilite=stabilite, composantes=composantes,
    )


@dataclass(frozen=True)
class Richesse:
    """Ce que le dossier contiendra, annoncé dans l'aperçu avant de le générer."""
    nb_exploitants: int
    nb_cessions: int
    nb_cessions_avec_prix: int
    nb_exercices_publies: int
    nb_exercices_confidentiels: int
    nb_procedures: int


def richesse(exploitants: list[Exploitant], cessions: list[CessionLocal], exercices: list[Exercice],
             procedures: list[Procedure]) -> Richesse:
    return Richesse(
        nb_exploitants=len(exploitants), nb_cessions=len(cessions),
        nb_cessions_avec_prix=sum(1 for c in cessions if c.cession.prix),
        nb_exercices_publies=sum(1 for e in exercices if e.statut == STATUT_PUBLIE),
        nb_exercices_confidentiels=sum(1 for e in exercices if e.statut == STATUT_CONFIDENTIEL),
        nb_procedures=len(procedures),
    )
