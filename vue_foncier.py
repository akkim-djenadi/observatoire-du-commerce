"""Page « Foncier commercial » : qui possède les murs des commerces, petits propriétaires ou foncières ?"""
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import comparaison as C
import etablissements
import foncier as F
import foncier_donnees as FD
from http_client import SourceIndisponible
from ui_charts import ANTHRACITE, TERRACOTTA, _style
from ui_theme import en_tete
from ui_ville import choisir_commune

CACHE_TTL_S = 6 * 3600
SECTIONS_ECUSSON = ["HM", "HN", "HO", "HP"]
COULEURS = {F.PETITS: "#7A9A4E", F.FONCIERES: TERRACOTTA, F.PUBLICS: "#3F7C8C", F.AUTRES: "#B9AFA8"}
TOUT, ZONE, RUES, SECTIONS = "Tout le périmètre", "Une zone", "Des rues", "Des sections cadastrales"


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def _locaux(code_insee: str, version: float) -> pd.DataFrame:
    """`version` (date du fichier de la ville) : une ville préparée à nouveau n'est pas lue depuis le cache."""
    return F.locaux_de_la_ville(code_insee)


def _version(code_insee: str) -> float:
    fichiers = [FD.fichier_commerces(code_insee), FD.fichier_locaux(code_insee)]
    return max((f.stat().st_mtime for f in fichiers if f.exists()), default=0.0)


def _prete(code_insee: str) -> bool:
    if code_insee == F.CODE_MONTPELLIER:
        return FD.fichier_locaux(code_insee).exists()
    return FD.ville_prete(code_insee)


def _preparer(commune: C.Commune) -> None:
    st.info(f"Les données de **{commune.nom}** ne sont pas encore prêtes : il faut récupérer ses commerces actifs "
            "(Sirene) et les locaux de ses personnes morales (DGFiP). Comptez environ une minute, puis la ville reste "
            "disponible.")
    if st.button(f"Préparer les données de {commune.nom}", type="primary", icon=":material/download:"):
        with st.status(f"Préparation de {commune.nom}…", expanded=True) as statut:
            try:
                statut.write("Commerces actifs (Sirene)… puis propriétaires (DGFiP)…")
                FD.preparer_ville(commune.code_insee)
            except (SourceIndisponible, etablissements.CollecteIncomplete, OSError, ValueError) as exc:
                statut.update(label="Préparation impossible", state="error")
                st.error(f"Les données n'ont pas pu être récupérées ({exc}). Réessayez dans un instant.")
                return
            statut.update(label="Données prêtes", state="complete")
        st.rerun()


def _choisir_perimetre(locaux: pd.DataFrame, commune: C.Commune) -> tuple[pd.DataFrame, str, int]:
    montpellier = commune.code_insee == F.CODE_MONTPELLIER
    base = "Centre-ville de Montpellier" if montpellier else commune.nom
    modes = [TOUT, ZONE, RUES, SECTIONS] if montpellier else [TOUT, RUES, SECTIONS]
    c1, c2, c3 = st.columns([1.1, 1.6, 0.9])
    mode = c1.radio("Périmètre", modes, key=f"foncier_mode_{commune.code_insee}",
                    format_func=lambda m: f"Tout le centre-ville" if m == TOUT and montpellier else
                    ("Toute la commune" if m == TOUT else m))
    if mode == ZONE:
        zones = sorted(locaux["zone"].dropna().unique())
        zone = c2.selectbox("Zone", zones, index=zones.index("Écusson (cœur historique)") if
                            "Écusson (cœur historique)" in zones else 0)
        choisis, nom = locaux[locaux["zone"] == zone], zone
    elif mode == RUES:
        rues = F.rues_par_importance(locaux)
        nombre = dict(rues)
        choix = c2.multiselect("Rues", [r for r, _ in rues], default=[r for r, _ in rues[:1]],
                               format_func=lambda r: f"{F.joli_nom_de_rue(r)} ({nombre[r]} {'locaux' if nombre[r] > 1 else 'local'})",
                               placeholder="Tapez le nom d'une rue…", key=f"foncier_rues_{commune.code_insee}",
                               help="Triées de la plus commerçante à la moins commerçante.")
        choisis = locaux[locaux["rue"].isin(choix)]
        nom = f"{base} · " + (", ".join(F.joli_nom_de_rue(r) for r in choix[:3]) + (f" et {len(choix) - 3} autres" if len(choix) > 3 else ""))
    elif mode == SECTIONS:
        sections = sorted(locaux["section"].dropna().unique())
        defaut = [s for s in SECTIONS_ECUSSON if s in sections] if montpellier else []
        codes = c2.multiselect("Sections cadastrales", sections, default=defaut, key=f"foncier_sections_{commune.code_insee}",
                               help="Pour Montpellier, les sections de l'Écusson sont proposées par défaut.")
        choisis, nom = locaux[locaux["section"].isin(codes)], f"{base} · sections {', '.join(codes)}"
    else:
        choisis, nom = locaux, base
    seuil = c3.slider("SCI « petite » jusqu'à", 1, 10, F.SEUIL_DEFAUT, help="Nombre maximal de locaux détenus dans le "
                      "périmètre pour qu'une SCI soit comptée comme petit propriétaire. Au-delà : multi-détenteur.",
                      format="%d locaux")
    return choisis, nom, seuil


def _pct(v: float | None) -> str:
    return "—" if v is None else f"{v:.1f} %".replace(".", ",")


def _indicateurs(d: F.DiagnosticFoncier) -> None:
    s = d.synthese.set_index("Catégorie")
    t = st.columns(4)
    t[0].metric("Locaux commerciaux", f"{d.nb_locaux:,}".replace(",", " "),
                help=f"Adresses où un commerce est actif, par propriétaire. Dont {d.nb_particuliers_presumes} présumés "
                     "détenus par des particuliers.")
    t[1].metric("Indépendance commerciale", _pct(d.taux_independance),
                help="Part des locaux détenus par des petits propriétaires (particuliers et petites SCI).")
    t[2].metric("Foncières & investisseurs", _pct(s.loc[F.FONCIERES, "% du parc commercial"]),
                help="SA, SAS, SCPI, OPCI et tout propriétaire détenant plus de locaux que le seuil choisi.")
    t[3].metric("Concentration top 10", _pct(d.concentration_top10),
                help=f"Part du parc détenue par les 10 premiers propriétaires (top 5 : {_pct(d.concentration_top5)}).")


def _donut(d: F.DiagnosticFoncier) -> go.Figure:
    s = d.synthese[d.synthese["Nb locaux"] > 0]
    fig = go.Figure(go.Pie(
        labels=list(s["Catégorie"]), values=s["Nb locaux"], hole=0.6, sort=False, direction="clockwise",
        marker=dict(colors=[COULEURS[c] for c in s["Catégorie"]], line=dict(color="white", width=2)),
        texttemplate="%{percent:.0%}", textposition="outside", textfont=dict(size=13),
        hovertemplate="%{label}<br>%{value} locaux · %{percent:.1%}<extra></extra>",
    ))
    fig.update_layout(annotations=[dict(text=f"<b>{_pct(d.taux_independance)}</b><br>du parc chez de<br>petits propriétaires",
                                        showarrow=False, font=dict(size=13, color=ANTHRACITE))])
    fig = _style(fig, 360)
    fig.update_layout(showlegend=True, legend=dict(orientation="h", y=-0.08, x=0.5, xanchor="center"),
                      margin=dict(t=30, b=10, l=10, r=10))
    return fig


def _histogramme(d: F.DiagnosticFoncier) -> go.Figure:
    t = d.distribution
    series = (("Personnes morales", TERRACOTTA), ("Particuliers présumés", "#7A9A4E"))
    fig = go.Figure([go.Bar(x=list(t["Tranche"]), y=list(t[nom]), name=nom, marker_color=couleur,
                            text=[str(v) if v else "" for v in t[nom]], textposition="outside", cliponaxis=False)
                     for nom, couleur in series])
    fig = _style(fig, 320)
    fig.update_layout(barmode="group", showlegend=True, margin=dict(t=30))
    fig.update_xaxes(type="category")
    fig.update_yaxes(rangemode="tozero", range=[0, max(int(t[[n for n, _ in series]].to_numpy().max()), 1) * 1.15])
    return fig


def _telechargements(d: F.DiagnosticFoncier) -> None:
    c1, c2, c3 = st.columns(3)
    nom = f"diagnostic_foncier_{date.today():%Y-%m-%d}"
    c1.download_button("Compte rendu (Markdown)", d.vers_markdown(date.today()).encode("utf-8"), f"{nom}.md",
                       mime="text/markdown", icon=":material/description:", width="stretch")
    c2.download_button("Synthèse (CSV)", d.vers_csv(), f"{nom}.csv", mime="text/csv", icon=":material/table_view:",
                       width="stretch")
    detail = d.locaux.drop(columns=["latitude", "longitude", "proprietaire"]).rename(columns={
        "adresse": "Adresse", "rue": "Rue", "zone": "Zone", "section": "Section", "denomination": "Propriétaire", "forme": "Forme",
        "forme_libelle": "Forme juridique", "groupe": "Groupe DGFiP", "particulier": "Particulier présumé",
        "nb_commerces": "Commerces actifs", "nb_locaux_proprietaire": "Locaux du propriétaire", "categorie": "Catégorie"})
    c3.download_button("Détail par adresse (CSV)", detail.to_csv(index=False, sep=";").encode("utf-8-sig"),
                       f"{nom}_detail.csv", mime="text/csv", icon=":material/list:", width="stretch")


def page() -> None:
    en_tete("Foncier commercial", "Qui possède les murs des commerces ? Petits propriétaires, foncières et "
            "investisseurs, acteurs publics : la répartition du parc commercial et sa concentration.",
            surtitre="Outils · Foncier commercial")
    nom_ville, commune = choisir_commune(defaut="Montpellier", cle="foncier", en_ligne=True)
    if commune is None:
        st.info("Choisissez une commune dans la liste.")
        return
    if not _prete(commune.code_insee):
        _preparer(commune)
        return
    with st.spinner("Croisement des commerces et des propriétaires…"):
        locaux = _locaux(commune.code_insee, _version(commune.code_insee))
    if locaux.empty:
        st.warning(f"Aucun commerce actif trouvé à {commune.nom}.")
        return
    choisis, nom, seuil = _choisir_perimetre(locaux, commune)
    if choisis.empty:
        st.warning("Aucun local commercial dans ce périmètre : choisissez au moins une rue ou une section.")
        return
    d = F.generer_diagnostic_foncier(choisis, seuil, nom)
    _indicateurs(d)

    st.markdown("##### Qui détient les murs ?")
    gauche, droite = st.columns([0.9, 1.3], gap="large")
    gauche.plotly_chart(_donut(d), width="stretch")
    tableau = pd.DataFrame({
        "Catégorie": d.synthese["Catégorie"], "Propriétaires": d.synthese["Nb propriétaires"],
        "% des propriétaires": d.synthese["% des propriétaires"].map(_pct), "Locaux": d.synthese["Nb locaux"],
        "% du parc": d.synthese["% du parc commercial"].map(_pct)})
    droite.dataframe(tableau, hide_index=True, width="stretch")
    droite.caption("Deux lectures : la part des **propriétaires** (combien d'acteurs) et la part du **parc** (combien "
                   "de locaux ils détiennent).")
    droite.markdown("\n".join(f"- **{c}** : {F.libelle(c, seuil).split('(', 1)[1].rstrip(')')}" for c in F.CATEGORIES))

    st.markdown("##### Propriétaires selon le nombre de locaux détenus")
    st.plotly_chart(_histogramme(d), width="stretch")
    st.markdown("##### Les 10 premiers propriétaires")
    st.dataframe(d.top.assign(**{"% du parc": d.top["% du parc"].map(_pct)}), hide_index=True, width="stretch")

    with st.expander("Méthode et limites"):
        st.markdown(d.vers_markdown().split("## Méthode et limites", 1)[1])
        st.caption("Sources : DGFiP, fichier des locaux des personnes morales (version unifiée, data.gouv.fr) · "
                   "INSEE, Sirene · Etalab, cadastre.")
    _telechargements(d)
