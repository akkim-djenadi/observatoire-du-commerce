"""Graphiques et tableaux du « Dossier Local Commercial » (module Histoire du Commerce).

Couleurs validées (outil dataviz, mode clair) : terracotta = en activité, bleu = exploitation terminée.
Une fin estimée garde la couleur et prend des hachures : l'information ne repose jamais sur la couleur seule.
"""
from datetime import date, timedelta

import pandas as pd
import plotly.graph_objects as go

from services.indicateurs import Exercice
from services.reconciliation import CessionLocal, Exploitant, Procedure, Vacance
from ui_charts import _style
from vitalite_data import date_fr

EN_ACTIVITE = "#BB502E"
TERMINEE = "#2A78D6"
VACANT = "#D9D2CC"
# Ordre fixe des couleurs d'exploitants (palette catégorielle validée)
CATEGORIES = ["#BB502E", "#2A78D6", "#1BAF7A", "#EDA100", "#E87BA4", "#008300", "#6250D6"]
AUTRES = "#9A918B"
MARQUE_ESTIMEE = "≈"
LIGNE_VACANCE = "Sans exploitant connu"


def libelle_exploitant(x: Exploitant) -> str:
    """« LE COMPTOIR (SOC X) · 2015 » : l'année distingue deux passages d'une même enseigne."""
    return f"{x.etab.libelle[:42]} · {(x.debut or '?')[:4]}"


def date_affichee(iso: str, estimee: bool = False) -> str:
    return f"{MARQUE_ESTIMEE} {date_fr(iso)}" if iso and estimee else date_fr(iso)


def euros(valeur: float | None) -> str:
    return "" if valeur is None else f"{valeur:,.0f} €".replace(",", " ")


def duree(jours: int | None) -> str:
    if jours is None:
        return ""
    ans, mois = divmod(round(jours / 30.44), 12)
    morceaux = [f"{ans} an{'s' if ans > 1 else ''}" if ans else "", f"{mois} mois" if mois else ""]
    return " ".join(m for m in morceaux if m) or "moins d'un mois"


# --- Tableaux ---------------------------------------------------------------------------------------------
def _fin_texte(x: Exploitant) -> str:
    if x.en_activite:
        return "En activité"
    if x.fin_inconnue:
        return "Fermé, date inconnue"
    return date_affichee(x.fin, x.fin_estimee)


def _verification_texte(x: Exploitant) -> str:
    v = x.verification
    if not v:
        return ""
    texte = f"{'Corrigé' if v.statut == 'corrige' else 'Vérifié'} le {date_fr(v.date_verification)}"
    return texte + (f" ({v.verifie_par})" if v.verifie_par else "")


def tableau_exploitants(exploitants: list[Exploitant], aujourdhui: date) -> pd.DataFrame:
    return pd.DataFrame([{
        "Exploitant": x.etab.nom, "Enseigne": x.etab.enseigne, "Code NAF": x.etab.naf,
        "Début": date_fr(x.debut), "Fin": _fin_texte(x),
        "Source de la fin": x.fin_source or ("" if x.en_activite else "aucune"),
        "Durée": (MARQUE_ESTIMEE + " " if x.fin_estimee else "") + duree(x.duree_jours(aujourdhui)),
        "SIRET": x.etab.siret, "Sites de l'entreprise": x.etab.nb_etablissements or None,
        "Vérifié terrain": _verification_texte(x),
    } for x in exploitants])


def tableau_vacances(periodes: list[Vacance]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Du": date_fr(v.debut), "Au": date_fr(v.fin), "Durée": duree(v.jours),
        "Fiabilité": f"{MARQUE_ESTIMEE} estimée (une borne est déduite)" if v.estimee else "Dates au registre",
    } for v in periodes])


def tableau_cessions(cessions: list[CessionLocal]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Date d'effet": date_affichee(c.cession.date_effet, not c.cession.date_effet_publiee),
        "Parution BODACC": date_fr(c.cession.date_parution),
        "Prix du fonds": euros(c.cession.prix) or "non publié",
        "Cédant": c.cession.cedant, "Cessionnaire": c.cession.acquereur, "Nature": c.cession.categorie,
        "Rattachement": "Adresse du local" if c.rattachement == "adresse" else "SIREN d'un exploitant + même rue",
        "Annonce": c.cession.url,
    } for c in cessions])


def tableau_procedures(procedures: list[Procedure]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Ouverture": date_fr(p.debut), "Exploitant": p.nom, "Situation": p.statut,
        "Étapes": " → ".join(f"{e[1]} ({date_fr(e[0])})" for e in p.etapes),
        "Avis publiés": p.nb_avis,
        "Portée": "Société à plusieurs sites : vise toute la société" if p.multi_sites else "Exploitant du local",
        "Annonce": p.url,
    } for p in procedures])


def tableau_exercices(exercices: list[Exercice], noms: dict[str, str]) -> pd.DataFrame:
    return pd.DataFrame([{
        "Exploitant": noms.get(e.siren, e.siren), "Exercice": e.annee, "Comptes": e.statut,
        "Chiffre d'affaires": euros(e.chiffre_affaires), "Résultat net": euros(e.resultat),
        "Effectif": e.effectif, "Source": e.source,
    } for e in exercices])


# --- Graphiques -------------------------------------------------------------------------------------------
def _barre(fig: go.Figure, y: str, debut: date, fin: date, style: tuple[str, str, str], montrer: bool,
           survol: str) -> None:
    couleur, motif, legende = style
    fig.add_trace(go.Bar(
        y=[y], x=[(fin - debut).total_seconds() * 1000], base=[debut.isoformat()], orientation="h",
        marker=dict(color=couleur, pattern=dict(shape=motif, fgcolor="white", size=6, solidity=0.35),
                    line=dict(color="white", width=2), cornerradius=4),
        name=legende, legendgroup=legende, showlegend=montrer, hovertemplate=survol + "<extra></extra>",
    ))


def _style_exploitant(x: Exploitant) -> tuple[str, str, str]:
    if x.en_activite:
        return EN_ACTIVITE, "", "En activité"
    if x.fin_estimee:
        return TERMINEE, "/", f"Terminée (fin {MARQUE_ESTIMEE} estimée)"
    return TERMINEE, "", "Terminée (date au registre)"


def _survol(x: Exploitant) -> str:
    fin = "aujourd'hui" if x.en_activite else (date_affichee(x.fin, x.fin_estimee) or "?")
    texte = f"<b>{x.etab.libelle}</b><br>NAF {x.etab.naf}<br>Du {date_fr(x.debut)} au {fin}"
    return texte + (f"<br>Fin {MARQUE_ESTIMEE} estimée : {x.fin_source}" if x.fin_estimee else "")


def frise(exploitants: list[Exploitant], periodes_vides: list[Vacance], aujourdhui: date) -> go.Figure:
    """Frise des exploitants (une ligne chacun) et des périodes sans exploitant connu (dernière ligne)."""
    fig = go.Figure()
    deja: set[str] = set()
    lignes = [libelle_exploitant(x) for x in exploitants]
    for x, y in zip(exploitants, lignes):
        if not x.debut:
            continue
        debut = date.fromisoformat(x.debut)
        if x.fin_inconnue:                       # fermé sans date connue : un repère, pas une durée inventée
            fig.add_trace(go.Scatter(
                x=[debut.isoformat()], y=[y], mode="markers+text", text=["  fin inconnue"],
                textposition="middle right", textfont=dict(color="#6B6460"),
                marker=dict(symbol="diamond", size=11, color=TERMINEE, line=dict(color="white", width=2)),
                name="Ouverture (fin inconnue)", legendgroup="inconnue", showlegend="inconnue" not in deja,
                hovertemplate=_survol(x) + "<br>Date de fermeture non publiée<extra></extra>"))
            deja.add("inconnue")
            continue
        fin = date.fromisoformat(x.fin) if x.fin else aujourdhui
        style = _style_exploitant(x)
        _barre(fig, y, debut, max(fin, debut + timedelta(days=15)), style, style[2] not in deja, _survol(x))
        deja.add(style[2])
    for v in periodes_vides:
        style = (VACANT, "/" if v.estimee else "",
                 LIGNE_VACANCE + (f" ({MARQUE_ESTIMEE} estimé)" if v.estimee else ""))
        _barre(fig, LIGNE_VACANCE, date.fromisoformat(v.debut), date.fromisoformat(v.fin), style,
               style[2] not in deja,
               f"<b>Local sans exploitant connu</b><br>{date_fr(v.debut)} → {date_fr(v.fin)}<br>{duree(v.jours)}")
        deja.add(style[2])
    if periodes_vides:
        lignes.append(LIGNE_VACANCE)
    _style(fig, hauteur=max(240, 46 * len(lignes) + 120))
    fig.update_layout(barmode="overlay", bargap=0.35)
    fig.update_yaxes(categoryorder="array", categoryarray=lignes, autorange="reversed", showgrid=False)
    fig.update_xaxes(type="date", showgrid=True, gridcolor="#EADFD6")
    return fig


def graphique_prix(cessions: list[CessionLocal]) -> go.Figure | None:
    """Prix des fonds vendus dans le temps (une seule série : pas de légende, dernier prix étiqueté)."""
    points = sorted((c.cession for c in cessions if c.cession.prix), key=lambda c: c.date_effet)
    if not points:
        return None
    etiquettes = [""] * (len(points) - 1) + [euros(points[-1].prix)]
    fig = go.Figure(go.Scatter(
        x=[c.date_effet for c in points], y=[c.prix for c in points], mode="lines+markers+text", text=etiquettes,
        textposition="top center", textfont=dict(color="#2B2B2B"), line=dict(color=EN_ACTIVITE, width=2),
        marker=dict(size=10, color=EN_ACTIVITE, line=dict(color="white", width=2)),
        customdata=[[c.cedant, c.acquereur, date_fr(c.date_effet)] for c in points],
        hovertemplate="<b>%{y:,.0f} €</b><br>%{customdata[2]}<br>%{customdata[0]} → %{customdata[1]}"
                      "<extra></extra>",
    ))
    _style(fig, hauteur=300)
    fig.update_layout(showlegend=False)
    fig.update_xaxes(type="date", tickformat="%Y")
    if len(points) == 1:                     # un seul point : une fenêtre de trois ans plutôt que des millisecondes
        annee = int(points[0].date_effet[:4])
        fig.update_xaxes(range=[f"{annee - 1}-06-01", f"{annee + 1}-06-30"], dtick="M12")
    fig.update_yaxes(rangemode="tozero", tickformat=",.0f", ticksuffix=" €")
    return fig


def graphique_exercices(exercices: list[Exercice], noms: dict[str, str], ordre: list[str],
                        mesure: str) -> go.Figure | None:
    """Chiffre d'affaires (mesure « ca ») ou résultat net publiés, par exercice et par exploitant."""
    champ = "chiffre_affaires" if mesure == "ca" else "resultat"
    fig = go.Figure()
    for i, siren in enumerate(ordre):     # la couleur suit l'exploitant (son rang d'arrivée), jamais la valeur
        lignes = [e for e in exercices if e.siren == siren and getattr(e, champ) is not None]
        if not lignes:
            continue
        nom = noms.get(siren, siren)[:40]
        fig.add_trace(go.Bar(
            x=[e.annee for e in lignes], y=[getattr(e, champ) for e in lignes], name=nom,
            marker=dict(color=CATEGORIES[i] if i < len(CATEGORIES) else AUTRES,
                        line=dict(color="white", width=2), cornerradius=4),
            hovertemplate=f"<b>{nom}</b><br>%{{x}} : %{{y:,.0f}} €<extra></extra>",
        ))
    if not fig.data:
        return None
    _style(fig, hauteur=300)
    fig.update_layout(showlegend=len(fig.data) > 1, bargap=0.3)
    fig.update_xaxes(type="category")
    fig.update_yaxes(tickformat=",.0f", ticksuffix=" €", zeroline=mesure != "ca", zerolinecolor="#6B6460")
    return fig
