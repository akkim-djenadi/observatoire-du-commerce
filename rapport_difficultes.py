"""Rapport « Commerces en difficulté » à partager : HTML A4 autonome, imprimé en PDF par Chrome si disponible.

Construit à partir de la recherche et des filtres affichés dans l'application (même contenu que l'écran).
"""
import html
import logging
import re
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import pandas as pd

import ui_charts
import ui_evolution_types as T
from comparaison import normaliser_nom
from explications import nombre
from fiche_aide import CONTACTS_AIDE
from note import CSS as CSS_NOTE, SYMBOLE, _figure, _md_gras, imprimer_pdf, trouver_chrome
from pipeline import Rapport
from ui_charts import ZONES_COURTES
from ui_data import Indicateurs

log = logging.getLogger(__name__)

CSS = CSS_NOTE + """
.frise { height: 14px; margin: 4px 0 10px; background: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' \
width='36' height='26' viewBox='0 0 36 26'%3E%3Cpath fill='%23BB502E' d='M0 26V0h36v26h-6V17a12 12 0 0 0-24 0V26z'/%3E\
%3C/svg%3E") repeat-x left bottom / auto 14px; }
h1 { text-transform: none; font-size: 22pt; }
.surtitre { font-family: 'Montserrat'; font-weight: 800; font-size: 8pt; letter-spacing: .16em; text-transform: uppercase;
  color: #BB502E; margin: 0 0 2px; }
.tuiles { grid-template-columns: repeat(5, 1fr); }
.hausse { color: #BB502E; font-weight: 600; } .baisse { color: #5E7A3A; font-weight: 600; }
table.liste { font-size: 7.8pt; line-height: 1.3; } table.liste td { vertical-align: top; padding: 2px 4px; }
table.liste tr { break-inside: avoid; } table.liste small { color: #6B6460; }
.contacts li { margin: 3px 0; }
.saut { break-before: page; }
"""


@dataclass(frozen=True)
class Document:
    """Rapport prêt à télécharger : PDF si Chrome est disponible, sinon HTML à imprimer depuis le navigateur."""
    contenu: bytes
    nom_fichier: str
    mime: str

    @property
    def est_pdf(self) -> bool:
        return self.mime == "application/pdf"


def _pct(v: float | None) -> str:
    return "—" if v is None else f"{v:+.1f} %".replace(".", ",")


def _plus_frequent(serie: pd.Series) -> tuple[str, int] | None:
    compte = serie.dropna().value_counts()
    return (str(compte.index[0]), int(compte.iloc[0])) if not compte.empty else None


def phrases_rapport(df: pd.DataFrame, ind: Indicateurs, courbe: T.CourbeCategories | None) -> list[str]:
    """L'essentiel en quelques phrases (gras en **…**), à partir des commerces affichés."""
    p = [f"**{ind.commerces} commerce{'s' if ind.commerces > 1 else ''}** du centre-ville figurent dans les "
         f"annonces de procédures collectives de la période ({ind.annonces} annonces)."]
    if ind.commerces:
        p.append(f"**{ind.a_accompagner}** peuvent encore être accompagnés (redressement, sauvegarde ou plan en "
                 f"cours) ; **{ind.liquidations}** sont en liquidation judiciaire.")
    zone = _plus_frequent(df["zone"]) if "zone" in df else None
    if zone and ind.commerces:
        part = f"{zone[1] / ind.commerces:.0%}".replace("%", " %")
        p.append(f"Zone la plus touchée : **{ZONES_COURTES.get(zone[0], zone[0])}**, avec {zone[1]} commerces "
                 f"({part} des commerces concernés).")
    secteur = _plus_frequent(df["secteur"]) if "secteur" in df else None
    if secteur:
        p.append(f"Secteur le plus représenté : **{secteur[0].lower()}** ({secteur[1]} commerces).")
    if courbe is not None and len(courbe.annees) >= 2:
        a, b = courbe.annees[0], courbe.annees[-1]
        avant, apres = courbe.valeur(T.TOUTES, a), courbe.valeur(T.TOUTES, b)
        taux = courbe.taux(T.TOUTES, a, b)
        p.append(f"De {a} à {b} ({courbe.fenetre.libelle} de chaque année), les défaillances passent de **{avant}** "
                 f"à **{apres}**" + ("." if taux is None else f" ({_pct(taux)})."))
    return p


MARGE_NOMS = 230     # place pour les noms de zones et de secteurs (barres horizontales)
MARGE_NOMBRES = 56   # place pour les valeurs de l'axe vertical


def _graphique(fig, premiere: bool, hauteur: int, gauche: int = MARGE_NOMBRES) -> str:
    """Marges fixes : à l'impression, Chrome n'ajuste pas les marges automatiques et rogne les étiquettes."""
    fig.update_layout(margin=dict(l=gauche, r=40, t=24, b=48))
    return _figure(fig, premiere, hauteur)


def _tuiles(ind: Indicateurs) -> str:
    items = [("Commerces", nombre(ind.commerces), "en procédure collective"),
             ("Annonces", nombre(ind.annonces), "publiées au BODACC"),
             ("À accompagner", nombre(ind.a_accompagner), "redressement, sauvegarde, plan"),
             ("En liquidation", nombre(ind.liquidations), "liquidation judiciaire"),
             ("Écusson", f"{ind.part_ecusson:.0%}".replace("%", " %"), "part des commerces")]
    return "".join(f'<div class="tuile"><small>{html.escape(t)}</small><b>{html.escape(v)}</b>'
                   f"<small>{html.escape(s)}</small></div>" for t, v, s in items)


def _texte(valeur: object) -> str:
    return "" if valeur is None or (isinstance(valeur, float) and pd.isna(valeur)) else str(valeur)


def _date(valeur: object) -> str:
    jour = pd.to_datetime(valeur, errors="coerce")
    return "" if pd.isna(jour) else f"{jour:%d/%m/%Y}"


def adresse_courte(adresse: str) -> str:
    """Sans code postal ni commune, identiques pour tout le centre-ville : « 1 rue X 34000 Montpellier » → « 1 rue X »."""
    return re.sub(r"\s*\b\d{5}\b.*$", "", adresse).strip() or adresse


def _cellule_commerce(nom: str, enseigne: str) -> str:
    """Enseigne en gras, raison sociale en dessous si elle est différente."""
    titre = enseigne or nom
    sous = f"<br><small>{html.escape(nom)}</small>" if enseigne and nom.casefold() != enseigne.casefold() else ""
    return f"<b>{html.escape(titre)}</b>{sous}"


def _liste(df: pd.DataFrame) -> str:
    lignes = "".join(
        f"<tr><td>{_cellule_commerce(_texte(r['nom']), _texte(r['enseigne']))}"
        f"</td><td>{html.escape(adresse_courte(_texte(r['adresse'])))}</td>"
        f"<td>{html.escape(ZONES_COURTES.get(r['zone'], _texte(r['zone'])))}</td>"
        f"<td>{html.escape(_texte(r['secteur']))}</td><td>{html.escape(_texte(r['statut']))}</td>"
        f'<td class="date">{_date(r["date_jugement"])}</td></tr>'
        for _, r in df.iterrows())
    return ('<table class="liste"><tr><th>Commerce</th><th>Adresse</th><th>Zone</th><th>Secteur</th><th>Statut</th>'
            f"<th>Dernier jugement</th></tr>{lignes}</table>")


def _evolution(courbe: T.CourbeCategories | None) -> str:
    if courbe is None or len(courbe.annees) < 2:
        return ""
    a, b = courbe.annees[0], courbe.annees[-1]
    lignes = "".join(
        f"<tr><td>{html.escape(c)}</td>" + "".join(f"<td>{v}</td>" for v in valeurs)
        + f'<td class="{"hausse" if (courbe.taux(c, a, b) or 0) > 0 else "baisse"}">{_pct(courbe.taux(c, a, b))}</td></tr>'
        for c, valeurs in courbe.valeurs.items())
    entete = "".join(f"<th>{x}</th>" for x in courbe.annees)
    return (f"<section><h2>Évolution par procédure, de {a} à {b}</h2>"
            f"{_graphique(T.graphique_taux(courbe, a, b), False, 300, MARGE_NOMS)}"
            f"<table><tr><th>Procédure</th>{entete}<th>De {a} à {b}</th></tr>{lignes}</table>"
            f"<p class=\"sous-titre\">Chaque année est comptée sur les mêmes jours ({courbe.fenetre.libelle}).</p></section>")


def construire_html(rap: Rapport, df: pd.DataFrame, annonces: pd.DataFrame, ind: Indicateurs,
                    filtres: str, aujourd_hui: date) -> str:
    """Rapport complet : chiffres, essentiel, graphiques, évolution, liste des commerces, contacts d'aide."""
    courbe = (T.courbe_categories(annonces, rap.debut, rap.fin, rap.debut.year, rap.fin.year)
              if rap.fin.year > rap.debut.year else None)
    essentiel = "".join(f"<li>{_md_gras(p)}</li>" for p in phrases_rapport(df, ind, courbe))
    par_annee = ui_charts.contient_annee_entiere(rap.debut, rap.fin)
    evolution = (ui_charts.evolution_par_annee(annonces, rap.debut, rap.fin) if par_annee
                 else ui_charts.evolution(annonces, rap.debut, rap.fin))
    contacts = "".join(f"<li><b>{html.escape(c.nom)}</b> : {html.escape(c.role)} <i>{html.escape(c.ou_trouver)}</i></li>"
                       for c in CONTACTS_AIDE)
    precision = f" · filtres : {html.escape(filtres)}" if filtres else ""
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<title>Commerces en difficulté · {html.escape(rap.ville)}</title><style>{CSS}</style></head><body>
<div class="marque">{SYMBOLE}<div>Observatoire<br><span>du Commerce</span></div></div>
<div class="frise"></div>
<p class="surtitre">Rapport · Procédures collectives</p>
<h1>Commerces en difficulté au centre-ville</h1>
<p class="sous-titre">{html.escape(rap.ville)} · parutions du {rap.debut:%d/%m/%Y} au {rap.fin:%d/%m/%Y}{precision}
· édité le {aujourd_hui:%d/%m/%Y}</p>
<div class="tuiles">{_tuiles(ind)}</div>
<h2>L'essentiel</h2><ul class="essentiel">{essentiel}</ul>
<section><h2>Par zone et statut</h2>{_graphique(ui_charts.par_zone(df), True, 300, MARGE_NOMS)}</section>
<section><h2>Par secteur</h2>{_graphique(ui_charts.par_secteur(df), False, 300, MARGE_NOMS)}</section>
<section><h2>Évolution {"année par année" if par_annee else "mois par mois"}</h2>{_graphique(evolution, False, 340)}</section>
{_evolution(courbe)}
<h2 class="saut">Liste des commerces ({len(df)})</h2>{_liste(df)}
<section><h2>Où orienter les commerçants</h2><ul class="contacts">{contacts}</ul></section>
<footer>Sources : BODACC (DILA), Sirene (INSEE) via l'API Recherche d'entreprises et Base Adresse Nationale, publiés sur
data.gouv.fr. Les commerces sont retenus d'après leur adresse dans le centre-ville ; le statut est celui du dernier
jugement publié. Observatoire du Commerce · application développée par Akkim Djenadi.</footer>
</body></html>"""


def slug(texte: str) -> str:
    """Morceau de nom de fichier sûr : « Saint-Étienne » → « saint-etienne »."""
    return re.sub(r"[^a-z0-9]+", "-", normaliser_nom(texte)).strip("-") or "ville"


def nom_fichier(rap: Rapport) -> str:
    return f"rapport_commerces_difficulte_{slug(rap.ville)}_{rap.debut}_{rap.fin}"


def produire(doc_html: str, base: str) -> Document:
    """PDF via Chrome sans affichage ; à défaut (Chrome absent ou en échec), le HTML à imprimer soi-même."""
    if trouver_chrome():
        try:
            with tempfile.TemporaryDirectory() as tmp:
                pdf = imprimer_pdf(doc_html, Path(tmp) / f"{base}.pdf")
                return Document(pdf.read_bytes(), f"{base}.pdf", "application/pdf")
        except (RuntimeError, subprocess.SubprocessError, OSError) as exc:
            log.warning("Rapport PDF impossible, HTML proposé à la place : %s", exc)
    else:
        log.info("Chrome introuvable : rapport proposé en HTML")
    return Document(doc_html.encode("utf-8"), f"{base}.html", "text/html")
