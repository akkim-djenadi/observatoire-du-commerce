"""Tableau de bord d'une ville quelconque, à partir des annonces BODACC agrégées par mois (toute la commune).

Disponible pour toutes les communes de France, contrairement à l'indice de vitalité (centre-ville de Montpellier).
"""
from dataclasses import dataclass
from datetime import date, timedelta

import pandas as pd

from comparaison import PAR_HABITANTS, Commune
from evolution_annuelle import taux_evolution
from explications import nombre

ANNEES_HISTORIQUE = 5        # années civiles affichées sur la courbe (dont l'année en cours)
SEUIL_STABLE_PCT = 3         # en dessous, une évolution est dite « stable »


@dataclass(frozen=True)
class Annee:
    annee: int
    defaillances: int
    creations: int
    partielle: bool

    @property
    def libelle(self) -> str:
        return f"{self.annee} *" if self.partielle else str(self.annee)


@dataclass(frozen=True)
class ChiffresVille:
    commune: Commune
    debut: date                  # 12 derniers mois complets
    fin: date
    defaillances: int
    creations: int
    radiations: int
    defaillances_avant: int      # 12 mois précédents
    creations_avant: int
    radiations_avant: int
    annees: tuple[Annee, ...]

    @property
    def evolution_defaillances(self) -> float | None:
        return taux_evolution(self.defaillances, self.defaillances_avant)

    @property
    def evolution_creations(self) -> float | None:
        return taux_evolution(self.creations, self.creations_avant)

    @property
    def evolution_radiations(self) -> float | None:
        return taux_evolution(self.radiations, self.radiations_avant)

    @property
    def defaillances_10000(self) -> float | None:
        pop = self.commune.population
        return round(self.defaillances * PAR_HABITANTS / pop, 1) if pop else None

    @property
    def dynamisme(self) -> float | None:
        """Créations pour 1 défaillance sur 12 mois."""
        return round(self.creations / self.defaillances, 1) if self.defaillances else None


def periode(aujourd_hui: date) -> tuple[date, date]:
    """Du 1er janvier d'il y a quatre ans au dernier jour du mois précédent (mois complets seulement)."""
    fin = aujourd_hui.replace(day=1) - timedelta(days=1)
    return date(fin.year - ANNEES_HISTORIQUE + 1, 1, 1), fin


def chiffres(commune: Commune, large: pd.DataFrame, fin: date) -> ChiffresVille:
    """`large` : une ligne par mois (colonnes mois, ouverture, creation, radiation), cf. comparaison.completer_mois."""
    d = large.assign(mois=pd.to_datetime(large["mois"])).sort_values("mois")
    d = d[d["mois"] <= pd.Timestamp(fin)]
    derniers, avant = d.tail(12), d.iloc[-24:-12]

    def somme(df: pd.DataFrame, col: str) -> int:
        return int(df[col].sum()) if not df.empty else 0

    annees = tuple(
        Annee(int(a), somme(g, "ouverture"), somme(g, "creation"), partielle=a == fin.year and fin.month < 12)
        for a, g in d.groupby(d["mois"].dt.year)
    )
    debut = (derniers["mois"].iloc[0].date() if not derniers.empty else fin)
    return ChiffresVille(commune, debut, fin, somme(derniers, "ouverture"), somme(derniers, "creation"),
                         somme(derniers, "radiation"), somme(avant, "ouverture"), somme(avant, "creation"),
                         somme(avant, "radiation"), annees)


def texte_evolution(pct: float | None) -> str:
    if pct is None:
        return ""
    if abs(pct) < SEUIL_STABLE_PCT:
        return "stable sur un an"
    return f"{'↑' if pct > 0 else '↓'} {abs(pct):.0f} % sur un an"


def delta_metrique(pct: float | None) -> str | None:
    """Évolution pour st.metric, qui ajoute lui-même la flèche : « +17 % sur un an » ; None si stable ou inconnue."""
    if pct is None or abs(pct) < SEUIL_STABLE_PCT:
        return None
    return f"{pct:+.0f} % sur un an"


def _sens(pct: float | None, nom: str) -> str:
    if pct is None:
        return ""
    if abs(pct) < SEUIL_STABLE_PCT:
        return f"{nom} stables par rapport aux 12 mois précédents"
    return f"{nom} en {'hausse' if pct > 0 else 'baisse'} de {abs(pct):.0f} % par rapport aux 12 mois précédents"


def phrases(ch: ChiffresVille) -> list[str]:
    """L'essentiel en langage simple (gras en **…**)."""
    periode_txt = f"de {ch.debut:%m/%Y} à {ch.fin:%m/%Y}"
    p = [f"{periode_txt}, **{nombre(ch.defaillances)} entreprises** de {ch.commune.nom} sont entrées en procédure "
         "collective (redressement, sauvegarde ou liquidation)"
         + (f" : {_sens(ch.evolution_defaillances, 'des défaillances')}." if ch.evolution_defaillances is not None
            else ".")]
    p[0] = p[0][0].upper() + p[0][1:]
    p.append(f"Dans le même temps, **{nombre(ch.creations)} entreprises ont été créées**"
             + (f", {_sens(ch.evolution_creations, 'des créations')}" if ch.evolution_creations is not None else "")
             + f", et {nombre(ch.radiations)} radiées.")
    if ch.dynamisme is not None:
        p.append(f"Soit **{nombre(ch.dynamisme, 1)} créations pour 1 défaillance** : plus ce chiffre est élevé, "
                 "plus le tissu d'entreprises se renouvelle.")
    if ch.defaillances_10000 is not None:
        p.append(f"Ramené à la population ({nombre(ch.commune.population)} habitants), cela fait "
                 f"**{nombre(ch.defaillances_10000, 1)} défaillances pour 10 000 habitants** sur un an.")
    return p
