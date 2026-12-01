"""Rapport PDF « tableau de bord » d'une ville, pour la ville choisie sur la page d'accueil."""
import html
from datetime import date

import ui_charts
from explications import nombre
from note import SYMBOLE, _md_gras
from rapport_difficultes import CSS, _graphique, _pct, slug
from tableau_ville import ChiffresVille, phrases

CSS_VILLE = CSS + "\n.tuile small.evol { font-weight: 600; color: #8A3A20; }\n"


def _sur_un_an(pct: float | None) -> str:
    return "" if pct is None else f"{_pct(pct)} sur un an"


def _tuiles(ch: ChiffresVille) -> str:
    items = [
        ("Défaillances", nombre(ch.defaillances), _sur_un_an(ch.evolution_defaillances)),
        ("Créations", nombre(ch.creations), _sur_un_an(ch.evolution_creations)),
        ("Radiations", nombre(ch.radiations), _sur_un_an(ch.evolution_radiations)),
        ("Pour 10 000 hab.", "—" if ch.defaillances_10000 is None else nombre(ch.defaillances_10000, 1),
         "défaillances sur 12 mois"),
        ("Dynamisme", "—" if ch.dynamisme is None else nombre(ch.dynamisme, 1), "créations pour 1 défaillance"),
    ]
    return "".join(f'<div class="tuile"><small>{html.escape(t)}</small><b>{html.escape(v)}</b>'
                   f'<small class="evol">{html.escape(s)}</small></div>' for t, v, s in items)


def _tableau_annees(ch: ChiffresVille) -> str:
    lignes = "".join(
        f"<tr><td>{html.escape(a.libelle)}</td><td>{nombre(a.defaillances)}</td><td>{nombre(a.creations)}</td>"
        f"<td>{'—' if not a.defaillances else nombre(a.creations / a.defaillances, 1)}</td></tr>"
        for a in ch.annees)
    return ("<table><tr><th>Année</th><th>Défaillances</th><th>Créations</th><th>Créations pour 1 défaillance</th>"
            f"</tr>{lignes}</table>")


def construire_html(ch: ChiffresVille, aujourd_hui: date) -> str:
    c = ch.commune
    libelles = [a.libelle for a in ch.annees]
    partielles = [a.partielle for a in ch.annees]
    defaillances = ui_charts.barres_annees(libelles, [a.defaillances for a in ch.annees], partielles)
    creations = ui_charts.barres_annees(libelles, [a.creations for a in ch.annees], partielles, couleur="#3F7C8C")
    essentiel = "".join(f"<li>{_md_gras(p)}</li>" for p in phrases(ch))
    population = f" · {nombre(c.population)} habitants" if c.population else ""
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8">
<title>Tableau de bord · {html.escape(c.nom)}</title><style>{CSS_VILLE}</style></head><body>
<div class="marque">{SYMBOLE}<div>Observatoire<br><span>du Commerce</span></div></div>
<div class="frise"></div>
<p class="surtitre">Rapport · Tableau de bord</p>
<h1>{html.escape(c.nom)} : les entreprises en chiffres</h1>
<p class="sous-titre">{html.escape(c.nom)} ({html.escape(c.departement)}){population} · 12 derniers mois : de
{ch.debut:%m/%Y} à {ch.fin:%m/%Y} · édité le {aujourd_hui:%d/%m/%Y}</p>
<div class="tuiles">{_tuiles(ch)}</div>
<h2>L'essentiel</h2><ul class="essentiel">{essentiel}</ul>
<section><h2>Défaillances par année</h2>{_graphique(defaillances, True, 260)}</section>
<section><h2>Créations d'entreprises par année</h2>{_graphique(creations, False, 260)}</section>
<section><h2>Année par année</h2>{_tableau_annees(ch)}
<p class="sous-titre">* Année en cours, jusqu'à fin {ch.fin:%m/%Y} : sa valeur est forcément plus basse.</p></section>
<footer>Source : annonces du BODACC (DILA) publiées sur data.gouv.fr, pour toute la commune et toutes les activités.
Défaillances : jugements d'ouverture de redressement, de sauvegarde ou de liquidation. Population : API Découpage
administratif (geo.api.gouv.fr). Observatoire du Commerce · application développée par Akkim Djenadi.</footer>
</body></html>"""


def nom_fichier(ch: ChiffresVille) -> str:
    return f"tableau_de_bord_{slug(ch.commune.nom)}_{ch.fin:%Y-%m}"
