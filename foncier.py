"""Diagnostic du foncier commercial : qui possède les murs des commerces d'un périmètre ?

Méthode, en trois temps :
1. Le parc commercial = les adresses où un commerce est actif (Sirene, déjà collecté par l'application).
2. Les propriétaires = les personnes morales qui détiennent un local en rez-de-chaussée à cette adresse (fichier
   DGFiP des locaux des personnes morales). Plusieurs lots d'un même propriétaire à une adresse comptent pour un
   local. Une adresse commerciale sans aucune personne morale au rez-de-chaussée est présumée détenue par un
   particulier ou une indivision (le fichier des personnes physiques n'est pas public).
3. Chaque propriétaire est classé : petits propriétaires, foncières et investisseurs, acteurs publics, autres.

Ligne de commande :  python3 foncier.py [--zone "Écusson (cœur historique)"] [--sections HM,HN,HO,HP] [--seuil 3]
"""
import argparse
import logging
import re
import sys
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd

import foncier_donnees as FD

log = logging.getLogger(__name__)

PETITS = "Petits propriétaires"
FONCIERES = "Foncières & investisseurs"
PUBLICS = "Acteurs publics & parapublics"
AUTRES = "Autres personnes morales"
CATEGORIES = (PETITS, FONCIERES, PUBLICS, AUTRES)
SEUIL_DEFAUT = 3
TRANCHES = (("1 local", 1, 1), ("2 à 3 locaux", 2, 3), ("4 à 10 locaux", 4, 10), ("Plus de 10 locaux", 11, None))

TYPES_VOIE = {"RUE", "R", "AVENUE", "AV", "AVE", "BOULEVARD", "BD", "BLD", "COURS", "CRS", "PLACE", "PL", "IMPASSE",
              "IMP", "ALLEE", "ALL", "QUAI", "QU", "ROUTE", "RTE", "CHEMIN", "CHE", "CH", "PASSAGE", "PAS", "SQUARE",
              "SQ", "ESPLANADE", "ESP", "TRAVERSE", "TRA", "RUELLE", "RLE", "PARVIS", "PROMENADE", "PROM", "VC"}
ARTICLES = {"DE", "DU", "DES", "LA", "LE", "LES", "L", "D"}
ABREVIATIONS = {"FBG": "FAUBOURG", "ST": "SAINT", "STE": "SAINTE", "GAL": "GENERAL", "MAL": "MARECHAL",
                "PDT": "PRESIDENT", "DR": "DOCTEUR", "PROF": "PROFESSEUR"}
DROITS_NON_PROPRIETAIRES = ("gérant", "syndic", "preneur", "locataire", "occupant")
GROUPES_PUBLICS = {"État", "région", "département", "commune", "office HLM", "établissements publics ou organismes associés",
                   "personnes morales représentant des sociétés d’économie mixte"}
FORMES_PUBLIQUES = {"EPIC", "EPA", "ETAT", "COM", "DEPT", "REG", "MET", "SEM", "SPL", "EPCI", "SIVU", "SIVOM", "SM"}
FORMES_CIVILES = {"SCI", "SC", "SCCV", "SCM", "SCP"}
# Locaux techniques (postes électriques, gaz) souvent au rez-de-chaussée des immeubles : pas des commerces
RESEAUX = re.compile(r"\bENEDIS\b|\bGRDF\b|\bGRT ?GAZ\b|^RTE\b|ELECTRICITE RESEAU DISTRIBUTION|GAZ RESEAU DISTRIBUTION")
# Aménageurs publics (SPL, sociétés d'aménagement des collectivités), même quand leur forme juridique est une SA
AMENAGEUR_PUBLIC = re.compile(r"(\bAMENAGEMENT\b|SOCIETE PUBLIQUE LOCALE|\bSPL\b).*\b(METROPOLE|VILLE|COMMUNE|"
                              r"DEPARTEMENT|REGION|AGGLOMERATION|COMMUNAUTE)\b")
FORMES_COMMERCIALES = {"SA", "SAS", "SASU", "SARL", "EURL", "SNC", "SCA", "SCS", "SE", "SELARL", "SELAS", "SAEM"}


def libelle(categorie: str, seuil: int) -> str:
    return {PETITS: f"Petits propriétaires (particuliers + SCI ≤ {seuil} locaux)",
            FONCIERES: "Foncières & investisseurs (SA, SAS, SCPI, multi-détenteurs)",
            PUBLICS: "Acteurs publics & parapublics (collectivités, HLM, SEM)",
            AUTRES: "Autres personnes morales (associations, copropriétés…)"}[categorie]


# --- Adresses ------------------------------------------------------------------------------------------------

def _mots(texte) -> list[str]:
    t = unicodedata.normalize("NFKD", str(texte or "")).encode("ascii", "ignore").decode().upper()
    return [ABREVIATIONS.get(m, m) for m in re.sub(r"[^A-Z0-9 ]", " ", t).split()]


def normaliser_voie(texte, retirer_type: bool) -> str:
    """« RUE DE L'ARGENTERIE » → « ARGENTERIE » : sans type de voie ni article, abréviations développées."""
    mots = _mots(texte)
    if retirer_type and mots and mots[0] in TYPES_VOIE:
        mots = mots[1:]
    while mots and mots[0] in ARTICLES:
        mots = mots[1:]
    return " ".join(mots)


def numero(valeur) -> int | None:
    m = re.match(r"\s*0*(\d+)", "" if valeur is None or (isinstance(valeur, float) and pd.isna(valeur)) else str(valeur))
    return int(m.group(1)) if m else None


def _est_proprietaire(droit) -> bool:
    d = str(droit or "").lower()
    return not any(mot in d for mot in DROITS_NON_PROPRIETAIRES)


def construire_locaux(commerces: pd.DataFrame, locaux_pm: pd.DataFrame, sections) -> pd.DataFrame:
    """Une ligne par local commercial : (adresse commerciale, propriétaire). Colonnes : adresse, rue, zone, section,
    proprietaire, denomination, forme, forme_libelle, groupe, particulier, nb_commerces, latitude, longitude."""
    c = commerces.assign(n=commerces["numero"].map(numero), v=commerces["voie"].map(lambda x: normaliser_voie(x, True)))
    c = c[c["n"].notna() & (c["v"] != "")]
    adresses = (c.groupby(["n", "v"], as_index=False)
                .agg(rue=("voie", "first"), zone=("zone", "first"), latitude=("latitude", "first"),
                     longitude=("longitude", "first"), nb_commerces=("v", "size")))
    adresses["adresse"] = adresses["n"].astype(int).astype(str) + " " + adresses["v"]

    if not locaux_pm.empty:
        noms = locaux_pm["denomination"].fillna("").map(lambda d: " ".join(_mots(d)))
        locaux_pm = locaux_pm[locaux_pm["code_droit_libelle"].map(_est_proprietaire) & ~noms.str.contains(RESEAUX)]
    pm = locaux_pm
    pm = pm.assign(n=pm["numero_voirie"].map(numero), v=pm["nom_voie"].map(lambda x: normaliser_voie(x, False)),
                   proprietaire=pm["numero_siren"].fillna(pm["denomination"]).astype(str))
    pm = (pm[pm["n"].notna()].groupby(["n", "v", "proprietaire"], as_index=False)
          .agg(denomination=("denomination", "first"), forme=("forme_juridique_abregee", "first"),
               forme_libelle=("forme_juridique_libelle", "first"), groupe=("groupe_personne_libelle", "first"),
               section=("section", "first")))

    lignes = adresses.merge(pm, on=["n", "v"], how="left")
    seuls = lignes["proprietaire"].isna()
    lignes["particulier"] = seuls
    lignes.loc[seuls, "proprietaire"] = "particulier:" + lignes.loc[seuls, "adresse"]
    lignes.loc[seuls, "denomination"] = "Particulier ou indivision (présumé)"
    sans_section = lignes["section"].isna()
    lignes.loc[sans_section, "section"] = [
        FD.section_du_point(lat, lon, sections) if sections and pd.notna(lat) and pd.notna(lon) else None
        for lat, lon in zip(lignes.loc[sans_section, "latitude"], lignes.loc[sans_section, "longitude"])]
    colonnes = ["adresse", "rue", "zone", "section", "proprietaire", "denomination", "forme", "forme_libelle", "groupe",
                "particulier", "nb_commerces", "latitude", "longitude"]
    return lignes[colonnes].fillna({"forme": "", "forme_libelle": "", "groupe": ""}).reset_index(drop=True)


# --- Classement des propriétaires -------------------------------------------------------------------------------

def classer(ligne: pd.Series, nb_locaux: int, seuil: int) -> str:
    """Catégorie d'un propriétaire. L'ordre des règles compte : public d'abord, puis multi-détenteurs."""
    if ligne["particulier"]:
        return PETITS
    forme, libelle_forme = str(ligne["forme"]).upper(), str(ligne["forme_libelle"]).lower()
    nom = str(ligne["denomination"]).upper()
    if (ligne["groupe"] in GROUPES_PUBLICS or forme in FORMES_PUBLIQUES or "économie mixte" in libelle_forme
            or AMENAGEUR_PUBLIC.search(" ".join(_mots(nom)))):
        return PUBLICS
    if nb_locaux > seuil:
        return FONCIERES                                       # multi-détenteur, SCI comprise
    if "placement" in libelle_forme or re.search(r"\b(SCPI|OPCI)\b", nom):
        return FONCIERES
    if forme in FORMES_CIVILES or "civile" in libelle_forme:
        return PETITS                                          # SCI patrimoniale ou familiale
    if forme in FORMES_COMMERCIALES or "société" in libelle_forme:
        return FONCIERES
    return AUTRES


# --- Diagnostic ---------------------------------------------------------------------------------------------------

def _pct(part: float, total: float) -> float | None:
    return round(part * 100 / total, 1) if total else None


def _txt_pct(v: float | None) -> str:
    return "—" if v is None else f"{v:.1f} %".replace(".", ",")


@dataclass(frozen=True)
class DiagnosticFoncier:
    perimetre: str
    seuil: int
    locaux: pd.DataFrame = field(repr=False)
    synthese: pd.DataFrame = field(repr=False)
    distribution: pd.DataFrame = field(repr=False)
    top: pd.DataFrame = field(repr=False)
    taux_independance: float | None
    concentration_top5: float | None
    concentration_top10: float | None

    @property
    def nb_locaux(self) -> int:
        return len(self.locaux)

    @property
    def nb_particuliers_presumes(self) -> int:
        return int(self.locaux["particulier"].sum()) if not self.locaux.empty else 0

    def vers_markdown(self, jour: date | None = None) -> str:
        s = self.synthese
        lignes = [f"# Diagnostic du foncier commercial · {self.perimetre}" if self.perimetre
                  else "# Diagnostic du foncier commercial", ""]
        if jour:
            lignes += [f"*Établi le {jour:%d/%m/%Y}.*", ""]
        lignes += [f"**{self.nb_locaux} locaux commerciaux** analysés, dont {self.nb_particuliers_presumes} présumés "
                   "détenus par des particuliers.", "",
                   "## Qui détient les murs ?", "",
                   "| Catégorie | Nb propriétaires | % des propriétaires | Nb locaux détenus | % du parc commercial |",
                   "|---|---|---|---|---|"]
        for _, r in s.iterrows():
            lignes.append(f"| {libelle(r['Catégorie'], self.seuil)} | {r['Nb propriétaires']} | "
                          f"{_txt_pct(r['% des propriétaires'])} | {r['Nb locaux']} | {_txt_pct(r['% du parc commercial'])} |")
        lignes += ["", "## Ratios", "",
                   f"- Taux d'indépendance commerciale : **{_txt_pct(self.taux_independance)}** des locaux détenus "
                   "par des petits propriétaires.",
                   f"- Concentration : le top 5 des propriétaires détient **{_txt_pct(self.concentration_top5)}** du "
                   f"parc, le top 10 **{_txt_pct(self.concentration_top10)}**.", "",
                   "## Les 10 premiers propriétaires", "",
                   "| Rang | Propriétaire | Catégorie | Forme | Nb locaux | % du parc |", "|---|---|---|---|---|---|"]
        for _, r in self.top.iterrows():
            lignes.append(f"| {r['Rang']} | {r['Propriétaire']} | {r['Catégorie']} | {r['Forme']} | {r['Nb locaux']} | "
                          f"{_txt_pct(r['% du parc'])} |")
        lignes += ["", "## Propriétaires par nombre de locaux détenus", "",
                   "| Tranche | Personnes morales | Particuliers présumés |", "|---|---|---|"]
        lignes += [f"| {r['Tranche']} | {r['Personnes morales']} | {r['Particuliers présumés']} |"
                   for _, r in self.distribution.iterrows()]
        lignes += ["", "## Méthode et limites", "",
                   "- Parc commercial : adresses où un commerce est actif (Sirene, INSEE).",
                   "- Propriétaires : personnes morales détenant un local en rez-de-chaussée à ces adresses (DGFiP, "
                   "fichier des locaux des personnes morales). Plusieurs lots d'un même propriétaire à une adresse "
                   "comptent pour un local.",
                   "- Une adresse commerciale sans personne morale au rez-de-chaussée est présumée détenue par un "
                   "particulier ou une indivision, et compte pour un propriétaire : le fichier des personnes physiques "
                   "n'est pas public.",
                   "- Le fichier DGFiP ne précise pas l'usage des locaux : un local de personne morale au rez-de-chaussée "
                   "d'une adresse commerciale est supposé être le commerce.",
                   f"- SCI détenant au plus {self.seuil} locaux dans le périmètre : petits propriétaires ; au-delà, "
                   "multi-détenteurs comptés avec les foncières."]
        return "\n".join(lignes) + "\n"

    def vers_csv(self) -> bytes:
        tableau = self.synthese.assign(Catégorie=self.synthese["Catégorie"].map(lambda c: libelle(c, self.seuil)))
        return tableau.to_csv(index=False, sep=";").encode("utf-8-sig")


def generer_diagnostic_foncier(df_locaux: pd.DataFrame, seuil: int = SEUIL_DEFAUT, perimetre: str = "") -> DiagnosticFoncier:
    """Répartition des locaux commerciaux entre petits propriétaires, foncières, acteurs publics et autres."""
    nb_par_proprietaire = df_locaux.groupby("proprietaire").size() if not df_locaux.empty else pd.Series(dtype=int)
    locaux = df_locaux.copy()
    locaux["nb_locaux_proprietaire"] = locaux["proprietaire"].map(nb_par_proprietaire)
    locaux["categorie"] = [classer(r, int(n), seuil) for (_, r), n in zip(locaux.iterrows(), locaux["nb_locaux_proprietaire"])]
    total_locaux, total_prop = len(locaux), locaux["proprietaire"].nunique()

    synthese = pd.DataFrame([{
        "Catégorie": cat,
        "Nb propriétaires": int(locaux.loc[locaux["categorie"] == cat, "proprietaire"].nunique()),
        "Nb locaux": int((locaux["categorie"] == cat).sum()),
    } for cat in CATEGORIES])
    synthese.insert(2, "% des propriétaires", synthese["Nb propriétaires"].map(lambda n: _pct(n, total_prop)))
    synthese["% du parc commercial"] = synthese["Nb locaux"].map(lambda n: _pct(n, total_locaux))

    proprietaires = (locaux.groupby("proprietaire")
                     .agg(nb=("proprietaire", "size"), particulier=("particulier", "first"),
                          denomination=("denomination", "first"), categorie=("categorie", "first"),
                          forme=("forme", "first"))
                     .reset_index()) if total_locaux else pd.DataFrame(
        columns=["proprietaire", "nb", "particulier", "denomination", "categorie", "forme"])
    identifies = proprietaires[~proprietaires["particulier"].astype(bool)].sort_values(["nb", "denomination"],
                                                                                       ascending=[False, True])
    top = identifies.head(10).reset_index(drop=True)
    top = pd.DataFrame({"Rang": range(1, len(top) + 1), "Propriétaire": top["denomination"], "Catégorie": top["categorie"],
                        "Forme": top["forme"], "Nb locaux": top["nb"].astype(int),
                        "% du parc": top["nb"].map(lambda n: _pct(n, total_locaux))})

    def compter(bas: int, haut: int | None, particulier: bool) -> int:
        p = proprietaires[proprietaires["particulier"].astype(bool) == particulier]
        return int(((p["nb"] >= bas) & ((p["nb"] <= haut) if haut else True)).sum())
    distribution = pd.DataFrame([{"Tranche": nom, "Personnes morales": compter(bas, haut, False),
                                  "Particuliers présumés": compter(bas, haut, True)} for nom, bas, haut in TRANCHES])

    petits = int((locaux["categorie"] == PETITS).sum())
    return DiagnosticFoncier(perimetre, seuil, locaux, synthese, distribution, top,
                             taux_independance=_pct(petits, total_locaux),
                             concentration_top5=_pct(int(identifies["nb"].head(5).sum()), total_locaux),
                             concentration_top10=_pct(int(identifies["nb"].head(10).sum()), total_locaux))


CODE_MONTPELLIER = "34172"


def locaux_de_la_ville(code_insee: str) -> pd.DataFrame:
    """Locaux commerciaux d'une commune. Montpellier : le centre-ville, dont l'application suit les commerces chaque
    mois ; ailleurs : toute la commune, préparée une fois avec foncier_donnees.preparer_ville."""
    if code_insee == CODE_MONTPELLIER and not FD.fichier_commerces(code_insee).exists():
        import offre
        import vitalite_data as VD
        commerces = offre.actifs_a(VD.charger().etablissements, date.today())
    else:
        commerces = FD.charger_commerces(code_insee)
    return construire_locaux(commerces, FD.charger_locaux(code_insee), FD.charger_sections(code_insee))


def locaux_du_perimetre(code_insee: str = CODE_MONTPELLIER) -> pd.DataFrame:
    return locaux_de_la_ville(code_insee)


PETITS_MOTS = {"de", "du", "des", "la", "le", "les", "et", "en", "aux", "au", "sur", "sous", "à"}


def joli_nom_de_rue(rue: str) -> str:
    """« RUE DE L'AIGUILLERIE » → « Rue de l'Aiguillerie »."""
    mots = []
    for i, mot in enumerate(str(rue).lower().split()):
        if "'" in mot:                                   # l'aiguillerie → l'Aiguillerie
            avant, apres = mot.split("'", 1)
            mot = (avant if i else avant.capitalize()) + "'" + apres.capitalize()
        elif i and mot in PETITS_MOTS:
            pass
        else:
            mot = "-".join(m.capitalize() for m in mot.split("-"))
        mots.append(mot)
    return " ".join(mots)


def rues_par_importance(locaux: pd.DataFrame) -> list[tuple[str, int]]:
    """Rues du périmètre, de celle qui compte le plus de locaux commerciaux à celle qui en compte le moins."""
    compte = locaux.groupby("rue").size()
    return sorted(((r, int(n)) for r, n in compte.items()), key=lambda x: (-x[1], x[0]))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Diagnostic du foncier commercial (Markdown + CSV).")
    p.add_argument("--zone", default="", help="Zone du centre-ville, ex. « Écusson (cœur historique) »")
    p.add_argument("--sections", default="", help="Sections cadastrales séparées par des virgules, ex. HM,HN,HO,HP")
    p.add_argument("--seuil", type=int, default=SEUIL_DEFAUT, help="Nombre maximal de locaux d'une SCI « petite »")
    args = p.parse_args(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    locaux = locaux_du_perimetre()
    perimetre = "Centre-ville de Montpellier"
    if args.zone:
        locaux, perimetre = locaux[locaux["zone"] == args.zone], args.zone
    if args.sections:
        codes = [s.strip().upper() for s in args.sections.split(",") if s.strip()]
        locaux, perimetre = locaux[locaux["section"].isin(codes)], f"{perimetre} · sections {', '.join(codes)}"
    diag = generer_diagnostic_foncier(locaux, args.seuil, perimetre)
    base = Path(__file__).resolve().parent / "rapports" / f"diagnostic_foncier_{date.today():%Y-%m-%d}"
    base.parent.mkdir(exist_ok=True)
    base.with_suffix(".md").write_text(diag.vers_markdown(date.today()), encoding="utf-8")
    base.with_suffix(".csv").write_bytes(diag.vers_csv())
    log.info("Diagnostic écrit : %s (.md et .csv)", base)
    return 0


if __name__ == "__main__":
    sys.exit(main())
