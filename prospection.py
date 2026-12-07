"""Prospection des élus et des CCI : chiffres BODACC par type de procédure, et mails rédigés avec ces chiffres.

Utilisé par le serveur MCP (mcp_bodacc.py) : on demande « rédige le mail pour Lattes » et les chiffres du jour
(liquidations, redressements, sauvegardes…) sont récupérés puis insérés dans le mail.
"""
import json
import statistics
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

import comparaison as C
from evolution_annuelle import taux_evolution
from http_client import get_json

TYPES = ("liquidations", "redressements", "sauvegardes", "conversions", "clotures")
_SANS_DEPOT = "NOT search(jugement, '\"avis de dépôt\"')"
CLAUSES = {
    "liquidations": f"{C.CLAUSE_OUVERTURE} AND search(jugement, 'liquidation')",
    "redressements": f"{C.CLAUSE_OUVERTURE} AND search(jugement, 'redressement')",
    "sauvegardes": f"{C.CLAUSE_OUVERTURE} AND search(jugement, 'sauvegarde')",
    "conversions": f"search(jugement, 'conversion') AND {_SANS_DEPOT}",
    "clotures": f"search(jugement, 'insuffisance') AND {_SANS_DEPOT}",
}
MOIS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre",
        "décembre")
DEJA_EN_SERVICE = {"34172"}          # communes où l'alerte et l'indice rue par rue tournent déjà (Montpellier)
DEPARTEMENTS_DEFAUT = ("34", "30", "11", "66")
POPULATION_MIN_DEFAUT = 10_000
PETITS_NOMBRES = 20                  # en dessous, on donne les nombres plutôt qu'un pourcentage
SEUIL_STABLE_PCT = 3
CIBLES = ("elu", "cci", "interco", "relance")
SITE = "destinationmontpellier.fr"
EXPERTISE = ("Fondateur et président de Montpellier Commerces Unis, j'accompagne au quotidien les commerçants et je "
             "connais les difficultés qu'ils rencontrent.")
SIGNATURE = f"Akkim Djenadi\n[Fonction] · [Téléphone]\n{SITE}"
DESINSCRIPTION = "Si vous ne souhaitez plus recevoir de messages de ma part, il suffit de me le dire."
CACHE = Path(__file__).resolve().parent / "cache"


# --- Chiffres -------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class ChiffresProcedures:
    """Procédures collectives d'une commune sur 12 mois complets, et sur les 12 mois précédents."""
    commune: C.Commune
    debut: date
    fin: date
    actuel: dict[str, int] = field(hash=False)
    precedent: dict[str, int] = field(hash=False)

    @property
    def defaillances(self) -> int:
        return sum(self.actuel[t] for t in ("liquidations", "redressements", "sauvegardes"))

    @property
    def defaillances_avant(self) -> int:
        return sum(self.precedent[t] for t in ("liquidations", "redressements", "sauvegardes"))

    def evolution(self, cle: str) -> float | None:
        if cle == "defaillances":
            return taux_evolution(self.defaillances, self.defaillances_avant)
        return taux_evolution(self.actuel[cle], self.precedent[cle])

    @property
    def pour_10000(self) -> float | None:
        pop = self.commune.population
        return round(self.defaillances * C.PAR_HABITANTS / pop, 1) if pop else None

    @property
    def periode_texte(self) -> str:
        return f"de {_mois(self.debut)} à {_mois(self.fin)}"

    def resume(self) -> str:
        c = self.commune
        evol = self.evolution("defaillances")
        lignes = [f"{c.nom} ({c.departement}) · {_n(c.population)} habitants · {self.periode_texte}",
                  f"- {_n(self.defaillances)} défaillances ("
                  + (f"{_pct(evol)} sur un an, " if evol is not None else "")
                  + f"{self.defaillances_avant} → {self.defaillances})"
                  + (f", soit {_d(self.pour_10000)} pour 10 000 habitants" if self.pour_10000 is not None else ""),
                  f"- dont {_pl(self.actuel['liquidations'], 'liquidation judiciaire', 'liquidations judiciaires')}, "
                  f"{_pl(self.actuel['redressements'], 'redressement judiciaire', 'redressements judiciaires')}, "
                  f"{_pl(self.actuel['sauvegardes'], 'sauvegarde', 'sauvegardes')}",
                  f"- {_pl(self.actuel['conversions'], 'conversion en liquidation', 'conversions en liquidation')}, "
                  f"{_pl(self.actuel['clotures'], 'clôture', 'clôtures')} pour insuffisance d'actif",
                  "Source : annonces officielles du BODACC, toute la commune, toutes activités."]
        return "\n".join(lignes)


def periode(aujourd_hui: date) -> tuple[date, date, date]:
    """(début des 12 mois précédents, début des 12 derniers mois complets, fin du dernier mois complet)."""
    fin = aujourd_hui.replace(day=1) - timedelta(days=1)
    suivant = fin + timedelta(days=1)
    return date(suivant.year - 2, suivant.month, 1), date(suivant.year - 1, suivant.month, 1), fin


def repartir(serie: pd.Series, debut: date) -> tuple[int, int]:
    """Somme mensuelle (index = premier jour du mois) : (12 derniers mois, 12 mois d'avant)."""
    index = pd.to_datetime(serie.index)
    recent = index >= pd.Timestamp(debut)
    return int(serie[recent].sum()), int(serie[~recent].sum())


def _par_mois(commune: C.Commune, debut: date, fin: date, clause: str) -> pd.Series:
    where = (f"{C.clause_commune(commune)} AND familleavis = 'collective' AND dateparution >= '{debut.isoformat()}' "
             f"AND dateparution <= '{fin.isoformat()}' AND {clause}")
    rows = get_json(C.BODACC_AGREGATS_URL, {"select": "count(*) as n", "where": where,
                                             "group_by": "date_format(dateparution, 'yyyy-MM') as mois"})
    return pd.Series({pd.Timestamp(f"{r['mois']}-01"): int(r["n"]) for r in rows or []}, dtype="int64")


def chiffres(commune: C.Commune, aujourd_hui: date) -> ChiffresProcedures:
    """Interroge le BODACC (une requête par type de procédure, en parallèle)."""
    debut_avant, debut, fin = periode(aujourd_hui)
    with ThreadPoolExecutor(max_workers=len(TYPES)) as pool:
        series = dict(zip(TYPES, pool.map(lambda t: _par_mois(commune, debut_avant, fin, CLAUSES[t]), TYPES)))
    actuel, precedent = {}, {}
    for t, s in series.items():
        actuel[t], precedent[t] = repartir(s, debut)
    return ChiffresProcedures(commune, debut, fin, actuel, precedent)


def communes_cibles(departements: tuple[str, ...] = DEPARTEMENTS_DEFAUT,
                    population_min: int = POPULATION_MIN_DEFAUT) -> list[C.Commune]:
    communes = []
    for dep in departements:
        for r in get_json(f"https://geo.api.gouv.fr/departements/{dep}/communes",
                          {"fields": C.CHAMPS_COMMUNE}) or []:
            if (r.get("population") or 0) >= population_min:
                communes.append(C._commune(r))
    return communes


def classement(aujourd_hui: date, departements: tuple[str, ...] = DEPARTEMENTS_DEFAUT,
               population_min: int = POPULATION_MIN_DEFAUT) -> list[ChiffresProcedures]:
    """Communes classées par défaillances pour 10 000 habitants ; résultat gardé en cache pour le mois."""
    _, _, fin = periode(aujourd_hui)
    fichier = CACHE / f"prospection_{fin:%Y-%m}_{'-'.join(departements)}_{population_min}.json"
    if fichier.exists():
        return [_depuis_json(d) for d in json.loads(fichier.read_text(encoding="utf-8"))]
    communes = communes_cibles(departements, population_min)
    with ThreadPoolExecutor(max_workers=4) as pool:
        tous = list(pool.map(lambda c: chiffres(c, aujourd_hui), communes))
    tous.sort(key=lambda ch: -(ch.pour_10000 or 0))
    CACHE.mkdir(parents=True, exist_ok=True)
    fichier.write_text(json.dumps([_vers_json(ch) for ch in tous], ensure_ascii=False), encoding="utf-8")
    return tous


def mediane(tous: list[ChiffresProcedures]) -> float | None:
    valeurs = [ch.pour_10000 for ch in tous if ch.pour_10000 is not None]
    return round(statistics.median(valeurs), 1) if valeurs else None


def _vers_json(ch: ChiffresProcedures) -> dict:
    return {"commune": asdict(ch.commune), "debut": ch.debut.isoformat(), "fin": ch.fin.isoformat(),
            "actuel": ch.actuel, "precedent": ch.precedent}


def _depuis_json(d: dict) -> ChiffresProcedures:
    c = d["commune"]
    commune = C.Commune(c["nom"], c["code_insee"], c["departement"], c["population"], tuple(c["codes_postaux"]))
    return ChiffresProcedures(commune, date.fromisoformat(d["debut"]), date.fromisoformat(d["fin"]),
                              d["actuel"], d["precedent"])


# --- Mails ----------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Mail:
    objet: str
    corps: str

    def texte(self) -> str:
        return f"Objet : {self.objet}\n\n{self.corps}"


def _n(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ")


def _d(x: float) -> str:
    return f"{x:.1f}".replace(".", ",")


def _pct(v: float) -> str:
    return f"{v:+.1f} %".replace(".", ",")


def _pl(n: int, singulier: str, pluriel: str) -> str:
    return f"{_n(n)} {singulier if n <= 1 else pluriel}"


def _mois(jour: date) -> str:
    return f"{MOIS[jour.month - 1]} {jour.year}"


def _bonjour(destinataire: str, civilite: str) -> str:
    nom = " ".join(x for x in (civilite.strip(), destinataire.strip()) if x)
    return f"Bonjour {nom}," if nom else "Bonjour,"


def _types_en_gras(ch: ChiffresProcedures) -> str:
    morceaux = [f"**{_pl(ch.actuel['liquidations'], 'liquidation judiciaire', 'liquidations judiciaires')}**",
                f"**{_pl(ch.actuel['redressements'], 'redressement judiciaire', 'redressements judiciaires')}**"]
    if ch.actuel["sauvegardes"]:
        morceaux.append(f"**{_pl(ch.actuel['sauvegardes'], 'sauvegarde', 'sauvegardes')}**")
    return ", ".join(morceaux[:-1]) + " et " + morceaux[-1]


def _types_courts(ch: ChiffresProcedures) -> str:
    morceaux = [_pl(ch.actuel["liquidations"], "liquidation", "liquidations"),
                _pl(ch.actuel["redressements"], "redressement", "redressements")]
    if ch.actuel["sauvegardes"]:
        morceaux.append(_pl(ch.actuel["sauvegardes"], "sauvegarde", "sauvegardes"))
    return ", ".join(morceaux)


def _phrase_evolution(ch: ChiffresProcedures) -> str:
    avant, maintenant = ch.defaillances_avant, ch.defaillances
    evol = ch.evolution("defaillances")
    if evol is None:
        return ""
    if min(avant, maintenant) < PETITS_NOMBRES:
        sens = "plus" if maintenant > avant else "moins" if maintenant < avant else "autant"
        return f"C'est {sens} que sur les 12 mois précédents, passant de {avant} à {maintenant}."
    if abs(evol) < SEUIL_STABLE_PCT:
        return f"C'est stable par rapport aux 12 mois précédents ({avant} → {maintenant})."
    sens = "hausse" if evol > 0 else "baisse"
    return (f"Le nombre de défaillances est en {sens} de {_d(abs(evol))} % par rapport aux 12 mois précédents "
            f"({avant} → {maintenant}).")


def _phrase_population(ch: ChiffresProcedures, mediane_regionale: float | None, perimetre: str) -> str:
    if ch.pour_10000 is None:
        return ""
    phrase = f"Rapporté à la population, cela fait **{_d(ch.pour_10000)} défaillances pour 10 000 habitants**"
    if mediane_regionale is not None:
        phrase += f", contre une médiane de {_d(mediane_regionale)} pour {perimetre}"
    return phrase + "."


def _phrase_issues(ch: ChiffresProcedures) -> str:
    conv, clot = ch.actuel["conversions"], ch.actuel["clotures"]
    if not conv and not clot:
        return ""
    morceaux = []
    if conv:
        morceaux.append(f"{_n(conv)} redressement{'s ont été convertis' if conv > 1 else ' a été converti'} en "
                        "liquidation")
    if clot:
        morceaux.append(f"{_n(clot)} procédure{'s se sont terminées' if clot > 1 else ' s’est terminée'} par une "
                        "clôture pour insuffisance d'actif")
    return ("Sur la même période, " + " et ".join(morceaux)
            + " : autant d'entreprises qui n'ont pas pu être sauvées.")


def _offre(communes: list[C.Commune]) -> str:
    villes = _liste_villes([c.nom for c in communes])
    deja = all(c.code_insee in DEJA_EN_SERVICE for c in communes)
    intro = (f"C'est ce que permet **{SITE}**, l'outil que j'ai conçu à partir des données publiques (BODACC, INSEE, "
             "DVF). " + ("Déjà en service à Montpellier, il offre :" if deja else
                         f"Déjà en service à Montpellier, il peut être déployé pour {villes} :"))
    return "\n".join([
        intro, "",
        "- **une alerte chaque semaine** sur les commerces du centre-ville qui entrent en procédure, avec les bons "
        "interlocuteurs (mandataire, CCI, tribunal de commerce) ;",
        "- **un indice de vitalité rue par rue** pour cibler les actions et en mesurer l'effet dans le temps ;",
        "- **des rapports prêts à présenter** en conseil ou à joindre à une demande de financement.",
    ])


def _de(nom: str) -> str:
    """« de Lattes », mais « d'Agde », « d'Uzès » : élision devant une voyelle ou un h muet courant."""
    return f"d'{nom}" if C.normaliser_nom(nom)[:1] in "aeiouyh" else f"de {nom}"


def _liste_villes(noms: list[str]) -> str:
    return noms[0] if len(noms) == 1 else ", ".join(noms[:-1]) + " et " + noms[-1]


def _fin(expertise: str, demande: str, signature: str, piece_jointe: str = "") -> list[str]:
    return [expertise, "", demande, "", DESINSCRIPTION, "", "Bien cordialement,", "", signature] + (
        ["", f"*Pièce jointe : {piece_jointe}*"] if piece_jointe else [])


def rediger_mail(ch: ChiffresProcedures, cible: str, mediane: float | None, perimetre: str, destinataire: str = "",
                 civilite: str = "", autres: list[ChiffresProcedures] = (), interco: str = "",
                 expertise: str = EXPERTISE, signature: str = SIGNATURE) -> Mail:
    """Mail de prospection pour `cible` (elu, cci, interco, relance), rempli avec les chiffres de `ch`."""
    if cible not in CIBLES:
        raise ValueError(f"Cible inconnue : {cible!r} (au choix : {', '.join(CIBLES)})")
    ville = ch.commune.nom
    objet_elu = f"{ville} : {_n(ch.defaillances)} entreprises en procédure collective en un an. Agir plus tôt, c'est possible"
    demande = "Je vous propose 20 minutes pour vous montrer ce que l'outil révèle de votre commune. Seriez-vous disponible [créneau 1] ou [créneau 2] ?"
    bonjour = _bonjour(destinataire, civilite)

    if cible == "relance":
        corps = [bonjour, "",
                 f"Je me permets de revenir vers vous au sujet des {_n(ch.defaillances)} défaillances d'entreprises "
                 f"enregistrées à {ville} {ch.periode_texte} ({_types_courts(ch)}).", "",
                 f"Si le sujet vous intéresse mais que le moment n'est pas idéal, je peux simplement vous envoyer chaque "
                 f"mois le tableau de bord {_de(ville)}, sans engagement. Et si quelqu'un d'autre suit ces questions dans "
                 "vos services, je serais heureux d'avoir son nom.", "",
                 DESINSCRIPTION, "", "Bien cordialement,", "", signature]
        return Mail(f"Re : {objet_elu}", "\n".join(corps))

    if cible == "cci":
        toutes = [ch, *autres]
        noms = [c.commune.nom for c in toutes]
        lignes = [f"- **{c.commune.nom}** : {_n(c.defaillances)} défaillances ({_types_courts(c)})"
                  + (f", soit {_d(c.pour_10000)} pour 10 000 habitants" if c.pour_10000 is not None else "")
                  + (f", {_pct(c.evolution('defaillances'))} sur un an" if c.evolution("defaillances") is not None
                     and min(c.defaillances, c.defaillances_avant) >= PETITS_NOMBRES else "")
                  for c in toutes]
        corps = [bonjour, "",
                 "L'accompagnement des entreprises en difficulté est au cœur de votre mission, et tout se joue sur le "
                 "délai : plus un commerçant est repéré tôt, plus il a de chances de s'en sortir.", "",
                 f"D'après les annonces officielles du BODACC, {ch.periode_texte} :", "", *lignes, ""]
        if mediane is not None:
            corps += [f"La médiane est de {_d(mediane)} défaillances pour 10 000 habitants pour {perimetre}.", ""]
        corps += [f"À Montpellier, **{SITE}** repère déjà chaque semaine les commerces du centre-ville qui entrent en "
                  "redressement ou en sauvegarde, et prépare pour chacun une **fiche d'aide** : mandataire, "
                  "administrateur, date limite de déclaration des créances, interlocuteurs utiles. Vos conseillers "
                  "peuvent ainsi appeler le commerçant dans les jours qui suivent le jugement, et non des mois plus "
                  f"tard. Je vous propose d'étendre ce suivi à {_liste_villes(noms)}.", ""]
        corps += _fin(expertise, "Je vous propose une démonstration de 20 minutes, puis un **pilote de 3 mois**. "
                      "Seriez-vous disponible [créneau 1] ou [créneau 2] ?", signature,
                      f"rapports {_de(_liste_villes(noms))} (PDF)")
        return Mail(f"Repérer plus tôt les commerçants en difficulté : {_liste_villes(noms)} en tête", "\n".join(corps))

    intro = (f"{ch.periode_texte[0].upper()}{ch.periode_texte[1:]}, **{_n(ch.defaillances)} entreprises {_de(ville)}** "
             f"sont entrées en procédure collective, d'après les annonces officielles du BODACC : {_types_en_gras(ch)}.")
    paragraphes = [intro, _phrase_evolution(ch), _phrase_population(ch, mediane, perimetre), _phrase_issues(ch)]
    corps = [bonjour, ""] + [x for p in paragraphes if p for x in (p, "")]
    if cible == "interco":
        territoire = interco or "votre territoire"
        corps += [f"**{SITE}** suit déjà ces chiffres pour chaque commune de {territoire} et les compare à ceux des "
                  "autres territoires. Le suivi détaillé en service à Montpellier (alerte chaque semaine sur les "
                  "commerces qui entrent en procédure, indice de vitalité rue par rue) peut être déployé sur votre "
                  "territoire, pour orienter vos actions de soutien au commerce et en mesurer l'effet.", ""]
        corps += _fin(expertise, "Je vous propose 20 minutes pour vous présenter le tableau de bord de votre "
                      "territoire. Seriez-vous disponible [créneau 1] ou [créneau 2] ?", signature,
                      f"rapport {_de(ville)} (PDF, 2 pages)")
        return Mail(f"{territoire} : {_n(ch.defaillances)} défaillances à {ville} en un an, un suivi commune par commune",
                    "\n".join(corps))
    corps += ["Derrière ces chiffres, il y a des commerces qui peuvent encore être sauvés : un redressement ou une "
              "sauvegarde laisse plusieurs mois pour agir, à condition d'être prévenu à temps.", "",
              _offre([ch.commune]), ""]
    corps += _fin(expertise, demande, signature, f"rapport {_de(ville)} (PDF, 2 pages)")
    return Mail(objet_elu, "\n".join(corps))
