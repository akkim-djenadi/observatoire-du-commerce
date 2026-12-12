"""Réconciliation : du registre et du BODACC à l'histoire d'un local physique.

Règles de fiabilité appliquées partout :
- une date n'est jamais inventée : toute date de fin ou de vacance déduite est marquée « estimée » avec sa source ;
- les ventes de fonds sont rattachées au local par son adresse normalisée ET par le SIREN des exploitants ;
- les avis BODACC successifs d'une même affaire (rectificatif, ouverture, plan, conversion, clôture) forment
  une seule procédure, pour ne pas multiplier les sinistres du local ;
- une procédure vise une société : pour une société à plusieurs établissements, elle est signalée comme telle et
  n'est retenue que si elle tombe pendant (ou juste après) l'exploitation du local.
"""
import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Iterable

from classify import AUTRE, CREANCES, statut
from config import COMMERCE_NAF_RE
from services import cle_local
from services.bodacc_client import AvisProcedure, Cession, Radiation
from services.sirene_client import Etablissement

# Codes NAF rév. 1 (avant 2008) des commerces : détail, hôtels-cafés-restaurants, services à la personne
NAF_REV1_COMMERCE_RE = re.compile(r"^(52\.[1-7]|55\.[1345]|93\.0[1-5]|70\.3|74\.8B|92\.7)")
OUVERTURES = {"Sauvegarde", "Redressement judiciaire (ouverture)", "Liquidation judiciaire (ouverture)"}
CLOTURES = {"Clôture pour insuffisance d'actif", "Clôture (extinction du passif)"}
DELAI_PROCEDURE_APRES_DEPART = timedelta(days=365)   # une procédure peut frapper un exploitant peu après son départ

SOURCE_REGISTRE = "registre Sirene"
SOURCE_CESSION = "vente du fonds publiée au BODACC"
SOURCE_RADIATION = "radiation publiée au BODACC"
SOURCE_SUCCESSEUR = "ouverture de l'exploitant suivant"
SOURCE_VERIFICATION = "vérification terrain"


def est_commerce(naf: str) -> bool:
    """Code NAF d'un commerce de rue (nomenclature actuelle ou d'avant 2008)."""
    return bool(COMMERCE_NAF_RE.match(naf or "") or NAF_REV1_COMMERCE_RE.match(naf or ""))


def _jour(iso: str) -> date | None:
    try:
        return date.fromisoformat((iso or "")[:10])
    except ValueError:
        return None


# --- Vérifications terrain (data/verifications_terrain.json) --------------------------------------------
@dataclass(frozen=True)
class Verification:
    siret: str
    statut: str            # « verifie », « exclu » (pas dans ce local), « corrige »
    date_verification: str
    date_debut: str = ""
    date_fin: str = ""
    verifie_par: str = ""
    note: str = ""


def lire_verifications(contenu: dict[str, Any]) -> dict[str, Verification]:
    """Fichier JSON → vérifications par SIRET (les lignes incomplètes ou inconnues sont ignorées)."""
    resultat = {}
    for v in contenu.get("verifications") or []:
        siret = re.sub(r"\D", "", str(v.get("siret") or ""))
        if len(siret) != 14 or v.get("statut") not in {"verifie", "exclu", "corrige"}:
            continue
        resultat[siret] = Verification(
            siret=siret, statut=v["statut"], date_verification=str(v.get("date_verification") or ""),
            date_debut=str(v.get("date_debut") or ""), date_fin=str(v.get("date_fin") or ""),
            verifie_par=str(v.get("verifie_par") or ""), note=str(v.get("note") or ""),
        )
    return resultat


# --- Chronologie des exploitants ------------------------------------------------------------------------
@dataclass(frozen=True)
class Exploitant:
    etab: Etablissement
    debut: str
    fin: str               # vide : en activité, ou fin inconnue (voir fin_source)
    fin_source: str        # d'où vient la date de fin ; vide si en activité ou inconnue
    fin_estimee: bool      # vrai si la fin est déduite (pas inscrite au registre)
    verification: Verification | None = None

    @property
    def en_activite(self) -> bool:
        return self.etab.actif and not self.fin

    @property
    def fin_inconnue(self) -> bool:
        return not self.etab.actif and not self.fin

    def duree_jours(self, aujourdhui: date) -> int | None:
        debut = _jour(self.debut)
        fin = _jour(self.fin) or (aujourdhui if self.en_activite else None)
        return (fin - debut).days if debut and fin and fin >= debut else None


def _vente_du_fonds(e: Etablissement, cessions: Iterable[Cession]) -> str:
    """Date de la première vente du fonds de cet établissement. Pour une entreprise à plusieurs sites (chaîne), la
    vente doit être publiée à l'adresse de l'établissement : ailleurs, c'est un autre magasin qui est vendu."""
    ventes = sorted(c.date_effet for c in cessions
                    if c.siren_cedant == e.siren and c.date_effet >= e.date_creation
                    and (e.cle in c.cles or e.nb_etablissements <= 1))
    return ventes[0] if ventes else ""


def _fin_deduite(e: Etablissement, cessions: Iterable[Cession], radiations: Iterable[Radiation],
                 debut_suivant: str) -> tuple[str, str]:
    """Fin d'un établissement fermé sans date au registre : vente de son fonds, radiation, ou successeur."""
    vente = _vente_du_fonds(e, cessions)
    if vente:
        return vente, SOURCE_CESSION
    if e.nb_etablissements <= 1:
        rads = sorted(r.date_parution for r in radiations if r.siren == e.siren and r.date_parution >= e.date_creation)
        if rads:
            return rads[0], SOURCE_RADIATION
    if debut_suivant:
        return debut_suivant, SOURCE_SUCCESSEUR
    return "", ""


def chronologie(etabs: list[Etablissement], cessions: list[Cession], radiations: list[Radiation],
                verifications: dict[str, Verification] | None = None) -> list[Exploitant]:
    """Exploitants successifs du local, du plus ancien au plus récent, avec leurs dates de fin (ou estimations)."""
    verifications = verifications or {}
    gardes = [e for e in etabs if (verifications.get(e.siret) or Verification("", "", "")).statut != "exclu"]
    gardes.sort(key=lambda e: (e.date_creation or "9999", e.siret))
    resultat = []
    for i, e in enumerate(gardes):
        suivant = next((s.date_creation for s in gardes[i + 1:] if s.date_creation > (e.date_creation or "")), "")
        if e.date_fermeture:
            fin, source, estimee = e.date_fermeture, SOURCE_REGISTRE, False
        elif e.actif:      # le registre peut retarder sur le BODACC : une vente publiée clôt l'exploitation
            vente = _vente_du_fonds(e, cessions)
            fin, source, estimee = (vente, SOURCE_CESSION, True) if vente else ("", "", False)
        else:
            fin, source = _fin_deduite(e, cessions, radiations, suivant)
            estimee = bool(fin)
        verif = verifications.get(e.siret)
        debut = e.date_creation
        if verif and verif.statut == "corrige":
            debut = verif.date_debut or debut
            if verif.date_fin:
                fin, source, estimee = verif.date_fin, SOURCE_VERIFICATION, False
        resultat.append(Exploitant(etab=e, debut=debut, fin=fin, fin_source=source, fin_estimee=estimee,
                                   verification=verif))
    return resultat


@dataclass(frozen=True)
class Vacance:
    debut: str
    fin: str
    jours: int
    estimee: bool          # une des deux bornes est déduite


def vacances(exploitants: list[Exploitant], aujourdhui: date) -> list[Vacance]:
    """Périodes sans exploitant connu entre deux occupations (jamais calculées sur une fin inconnue)."""
    periodes = []
    fin_courante: date | None = None
    fin_estimee = False
    for x in sorted(exploitants, key=lambda x: x.debut or "9999"):
        debut = _jour(x.debut)
        if debut is None:
            continue
        if fin_courante and debut > fin_courante + timedelta(days=1):
            periodes.append(Vacance(fin_courante.isoformat(), debut.isoformat(), (debut - fin_courante).days,
                                    fin_estimee))
        if x.fin_inconnue:
            fin_courante, fin_estimee = None, False       # on ne sait pas quand le local s'est libéré
            continue
        fin = _jour(x.fin) or aujourdhui
        if fin_courante is None or fin > fin_courante:
            fin_courante, fin_estimee = fin, x.fin_estimee
    return periodes


# --- Ventes de fonds ------------------------------------------------------------------------------------
@dataclass(frozen=True)
class CessionLocal:
    cession: Cession
    rattachement: str      # « adresse » ou « SIREN + rue » (avis publié sans numéro ou sous une autre graphie)
    acquereur_connu: bool  # l'acquéreur figure parmi les exploitants du local


def sans_rectifiees(annonces: list[Any]) -> list[Any]:
    """Écarte les annonces remplacées par un avis rectificatif (l'avis rectificatif fait foi)."""
    remplacees = {a.rectifie for a in annonces if a.rectifie}
    return [a for a in annonces if a.id.split("#")[0] not in remplacees]


def dedoublonner_cessions(cessions: list[Cession]) -> list[Cession]:
    """Une même vente publiée deux fois (insertion provisoire puis définitive, ou rectificatif) n'en fait qu'une.

    Clé : cédant + acquéreur + date d'effet ; à défaut d'identifiants, acquéreur + prix + mois de l'effet.
    On garde la parution la plus récente, qui complète ou corrige les précédentes.
    """
    par_cle: dict[tuple, Cession] = {}
    for c in sorted(sans_rectifiees(cessions), key=lambda c: c.date_parution):
        if c.siren_cedant or c.siren_acquereur:
            cle = (c.siren_cedant, c.siren_acquereur, c.date_effet)
        else:
            cle = (c.acquereur.upper(), c.prix, c.date_effet[:7])
        par_cle[cle] = c
    return sorted(par_cle.values(), key=lambda c: c.date_effet)


def cessions_du_local(cle: str | tuple[str, ...], par_adresse: list[Cession], par_siren: list[Cession],
                      exploitants: list[Exploitant]) -> list[CessionLocal]:
    """Ventes de fonds du local : à son adresse (ou à l'une de ses adresses s'il fait l'angle), ou d'un de ses
    exploitants dans la même rue."""
    cles = {cle} if isinstance(cle, str) else set(cle)
    sirens = {x.etab.siren for x in exploitants}
    voies = {cle_local.voie_de_cle(k) for k in cles}
    retenues: list[tuple[Cession, str]] = [(c, "adresse") for c in par_adresse if cles & set(c.cles)]
    for c in par_siren:
        meme_rue = any(cle_local.voie_de_cle(k) in voies for k in c.cles)
        if not cles & set(c.cles) and meme_rue and (c.siren_cedant in sirens or c.siren_acquereur in sirens):
            retenues.append((c, "SIREN + rue"))
    mode = {c.id: m for c, m in reversed(retenues)}                # « adresse » l'emporte
    uniques = dedoublonner_cessions([c for c, _ in retenues])
    return [CessionLocal(c, mode.get(c.id, "adresse"), c.siren_acquereur in sirens) for c in uniques]


# --- Procédures collectives -----------------------------------------------------------------------------
@dataclass(frozen=True)
class Procedure:
    """Une affaire judiciaire reconstituée à partir de tous ses avis."""
    siren: str
    nom: str
    debut: str
    etapes: tuple[tuple[str, str, str], ...]     # (date du jugement, type, nature publiée)
    statut: str
    nb_avis: int                                 # avis publiés (rectificatifs et doublons compris)
    multi_sites: bool                            # société à plusieurs établissements : vise toute la société
    url: str


def regrouper_procedures(avis: list[AvisProcedure], multi_sites: bool = False) -> list[Procedure]:
    """Avis d'un même SIREN → procédures : une nouvelle commence à chaque ouverture qui suit une clôture."""
    uniques: dict[tuple, AvisProcedure] = {}
    for a in sorted(sans_rectifiees(avis), key=lambda a: (a.date_jugement, a.date_parution)):
        uniques[(a.siren, a.type, a.date_jugement)] = a           # même jugement publié deux fois
    groupes: list[list[AvisProcedure]] = []
    for a in sorted(uniques.values(), key=lambda a: a.date_jugement):
        close = bool(groupes) and any(x.type in CLOTURES for x in groupes[-1])
        if not groupes or (a.type in OUVERTURES and close):
            groupes.append([a])
        else:
            groupes[-1].append(a)
    resultat = []
    for i, groupe in enumerate(groupes):
        debut = groupe[0].date_jugement
        suivant = groupes[i + 1][0].date_jugement if i + 1 < len(groupes) else "9999"
        resultat.append(Procedure(
            siren=groupe[0].siren, nom=groupe[0].nom, debut=debut,
            etapes=tuple((a.date_jugement, a.type, a.nature) for a in groupe),
            statut=statut([a.type for a in groupe]),
            nb_avis=sum(1 for a in avis if debut <= a.date_jugement < suivant), multi_sites=multi_sites,
            url=groupe[-1].url,
        ))
    return resultat


def procedures_du_local(exploitant: Exploitant, avis: list[AvisProcedure], aujourdhui: date) -> list[Procedure]:
    """Procédures de l'exploitant ouvertes pendant son exploitation du local (ou dans l'année qui suit)."""
    multi = exploitant.etab.nb_etablissements > 1
    debut = _jour(exploitant.debut) or date.min
    fin = (_jour(exploitant.fin) or aujourdhui) + DELAI_PROCEDURE_APRES_DEPART
    utiles = [a for a in avis if a.type != AUTRE]
    return [p for p in regrouper_procedures(utiles, multi)
            if debut <= (_jour(p.debut) or date.min) <= fin and any(t != CREANCES for _, t, _ in p.etapes)]

