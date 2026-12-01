"""Page d'accueil : le tableau de bord de la ville choisie (toute commune de France), le centre-ville de Montpellier
en détail, puis l'accès aux analyses et aux rapports, sans lancer de recherche."""
import html
from datetime import date

import pandas as pd
import streamlit as st

import comparaison as C
import rapport_difficultes
import rapport_ville
import tableau_ville as TV
import ui_charts
import vitalite_data as VD
from explications import nombre
from http_client import SourceIndisponible
from resume_vitalite import SEUIL_STABLE_PTS, _niveau, chiffres, entier_signe, phrases_essentiel
from ui_theme import en_tete
from ui_ville import choisir_commune
from vue_vitalite import _bandeau, donnees

CODE_MONTPELLIER = "34172"   # seule commune dont le centre-ville a un indice de vitalité (collecte mensuelle)
CACHE_TTL_S = 6 * 3600


def carte(label: str, valeur: str, unite: str = "", ligne: str = "", evolution: str = "",
          jauge: float | None = None) -> str:
    """Grande carte terracotta : un chiffre, une jauge facultative (0 à 100), une ligne et une évolution (HTML).

    `ligne` peut contenir **gras** ; le reste est échappé.
    """
    sens = "hausse" if evolution.startswith("↑") else "baisse" if evolution.startswith("↓") else "stable"
    ligne_html = "".join(f"<strong>{m}</strong>" if i % 2 else m
                         for i, m in enumerate(html.escape(ligne).split("**")))
    return (
        f'<section class="ocm-score" aria-label="{html.escape(label)}">'
        f'<p class="ocm-score-label">{html.escape(label)}</p>'
        f'<p class="ocm-score-valeur">{html.escape(valeur)}' + (f"<span>{html.escape(unite)}</span>" if unite else "")
        + "</p>"
        + ("" if jauge is None else
           f'<div class="ocm-jauge" role="img" aria-label="{jauge:.0f} sur 100">'
           f'<span style="width:{max(0.0, min(100.0, jauge)):.0f}%"></span></div>')
        + (f'<p class="ocm-score-niveau">{ligne_html}</p>' if ligne else "")
        + (f'<p class="ocm-score-delta ocm-{sens}">{html.escape(evolution)}</p>' if evolution else "")
        + "</section>"
    )


def carte_score(indice: float, delta: float | None, niveau: str) -> str:
    """Carte de l'indice de vitalité : valeur sur 100, jauge, niveau et évolution sur un an (HTML)."""
    if delta is None:
        evolution = ""
    elif abs(delta) < SEUIL_STABLE_PTS:
        evolution = "stable sur un an"
    else:
        evolution = f"{'↑' if delta > 0 else '↓'} {abs(delta):.0f} point{'s' if abs(delta) >= 2 else ''} sur un an"
    return carte("Indice de vitalité · centre-ville", f"{indice:.0f}", "/100", f"Niveau **{niveau}**", evolution,
                 jauge=float(indice))


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def _series_ville(commune: C.Commune, debut: date, fin: date) -> pd.DataFrame:
    return C.completer_mois(C.series_commune(commune, debut, fin), debut, fin)


def _section_ville(commune: C.Commune) -> TV.ChiffresVille | None:
    """La ville en chiffres sur 12 mois, et année par année ; None si le BODACC ne répond pas."""
    debut, fin = TV.periode(date.today())
    try:
        with st.spinner(f"Annonces BODACC de {commune.nom}…"):
            ch = TV.chiffres(commune, _series_ville(commune, debut, fin), fin)
    except (SourceIndisponible, ValueError) as exc:
        st.warning(f"Les chiffres de {commune.nom} sont momentanément indisponibles ({exc}). Réessayez dans un "
                   "instant.")
        return None
    st.markdown(f"##### {commune.nom} · 12 derniers mois")
    gauche, droite = st.columns([1, 1.65], gap="large")
    pour_10000 = ("" if ch.defaillances_10000 is None
                  else f"soit **{nombre(ch.defaillances_10000, 1)}** pour 10 000 habitants")
    gauche.markdown(carte(f"Défaillances · de {ch.debut:%m/%Y} à {ch.fin:%m/%Y}", nombre(ch.defaillances),
                          ligne=pour_10000, evolution=TV.texte_evolution(ch.evolution_defaillances)),
                    unsafe_allow_html=True)
    with droite:
        st.markdown("\n".join(f"- {p}" for p in TV.phrases(ch)))
    t = st.columns(4)
    t[0].metric("Créations", nombre(ch.creations), TV.delta_metrique(ch.evolution_creations),
                help="Entreprises créées sur les 12 derniers mois (toutes activités).")
    t[1].metric("Radiations", nombre(ch.radiations), TV.delta_metrique(ch.evolution_radiations),
                delta_color="off", help="Entreprises radiées du registre sur les 12 derniers mois.")
    t[2].metric("Dynamisme", "—" if ch.dynamisme is None else nombre(ch.dynamisme, 1),
                help="Créations pour 1 défaillance sur 12 mois : plus c'est élevé, plus le tissu se renouvelle.")
    t[3].metric("Population", "—" if not commune.population else nombre(commune.population),
                help="Population municipale (API Découpage administratif).")
    libelles, partielles = [a.libelle for a in ch.annees], [a.partielle for a in ch.annees]
    g1, g2 = st.columns(2)
    g1.markdown("###### Défaillances par année")
    g1.plotly_chart(ui_charts.barres_annees(libelles, [a.defaillances for a in ch.annees], partielles),
                    width="stretch")
    g2.markdown("###### Créations par année")
    g2.plotly_chart(ui_charts.barres_annees(libelles, [a.creations for a in ch.annees], partielles,
                                            couleur="#3F7C8C"), width="stretch")
    st.caption(f"Toute la commune, toutes activités, d'après les annonces du BODACC. * Année en cours, jusqu'à fin "
               f"{ch.fin:%m/%Y}.")
    return ch


def _section_centre_montpellier() -> None:
    """Le centre-ville de Montpellier en détail : indice de vitalité, l'essentiel du mois, repères, quartiers."""
    d = donnees()
    if d.historique.empty:
        return
    c = chiffres(d, date.today())
    st.markdown(f"##### Le centre-ville de Montpellier · {VD.mois_fr(d.dernier_mois)}")
    gauche, droite = st.columns([1, 1.65], gap="large")
    gauche.markdown(carte_score(c["indice"], c["delta"], _niveau(c["indice"])), unsafe_allow_html=True)
    with droite:
        st.markdown("\n".join(f"- {p}" for p in phrases_essentiel(d, c)[1:]))
    st.markdown("###### Quatre repères sur 12 mois")
    _reperes(c)
    st.markdown("###### Par quartier")
    _bandeau(d, d.indice_du_mois())
    st.caption(f"{nombre(c['stock'])} commerces actifs suivis · données collectées le {VD.date_fr(d.collecte_le)} · "
               "Sources : Sirene (INSEE), BODACC, DVF (data.gouv.fr).")


def _rapports(ch: TV.ChiffresVille | None, montpellier: bool) -> None:
    st.markdown("##### Rapports")
    c1, c2 = st.columns(2)
    if ch is not None:
        cle = (ch.commune, ch.fin)
        pret = st.session_state.get("rapport_ville")
        if pret is not None and pret[0] == cle:
            doc = pret[1]
            c1.download_button(f"Télécharger le rapport de {ch.commune.nom}" + (" (PDF)" if doc.est_pdf else " (HTML)"),
                               doc.contenu, file_name=doc.nom_fichier, mime=doc.mime, type="primary",
                               icon=":material/download:")
        elif c1.button(f"Préparer le rapport de {ch.commune.nom} (PDF)", icon=":material/picture_as_pdf:"):
            with st.spinner("Mise en page du rapport…"):
                doc = rapport_difficultes.produire(rapport_ville.construire_html(ch, date.today()),
                                                   rapport_ville.nom_fichier(ch))
            st.session_state["rapport_ville"] = (cle, doc)
            st.rerun()
    note = VD.derniere_note() if montpellier else None
    if note:
        c2.download_button(f"Note de conjoncture du centre-ville ({VD.mois_fr(note.stem[-7:])}, PDF)",
                           note.read_bytes(), file_name=note.name, mime="application/pdf",
                           icon=":material/download:")


def _reperes(c: dict) -> None:
    t = st.columns(4)
    t[0].metric("Solde de commerces", entier_signe(c["solde"]),
                help=f"Sur 12 mois : {c['ouvertures']} commerces ouverts, {c['fermetures']} fermés (Sirene).")
    t[1].metric("Défaillances", nombre(c["defaillances"]),
                help="Commerces entrés en redressement, sauvegarde ou liquidation sur 12 mois (BODACC).")
    t[2].metric("Prix des locaux", "—" if c["prix_m2"] is None else f"{nombre(c['prix_m2'])} €/m²",
                help=f"Prix médian au m² de {c['ventes']} ventes de locaux commerciaux sur 12 mois (DVF).")
    t[3].metric("Diversité de l'offre", f"{c['diversite'] * 100:.0f} %",
                help="100 % : toutes les familles d'activité à parts égales ; 0 % : une seule.")


def _explorer() -> None:
    import pages_app as P   # import ici : pages_app importe cette page
    cartes = [
        (P.DIFFICULTES, "Les commerces en redressement, sauvegarde ou liquidation, avec une fiche d'aide pour "
                        "chacun, et leur évolution d'une année sur l'autre."),
        (P.VITALITE, "L'indice de chaque rue, ses points forts et ses fragilités, mois par mois."),
        (P.INSTALLER, "Pour les porteurs de projet : locaux disponibles et repères rue par rue."),
        (P.COMPARER, "Montpellier face à d'autres villes : défaillances, créations, dynamisme."),
    ]
    for ligne in (cartes[:2], cartes[2:]):
        for col, (page, texte) in zip(st.columns(2), ligne):
            with col.container(border=True):
                st.page_link(page, label=page.title, icon=page.icon)
                st.caption(texte)


def page() -> None:
    en_tete("Tableau de bord du commerce",
            "Choisissez une ville : ses défaillances d'entreprises, ses créations et leur évolution, d'après les "
            "annonces officielles du BODACC. Pour **Montpellier**, le centre-ville est suivi en détail.",
            surtitre="Tableau de bord")
    nom, commune = choisir_commune(cle="accueil", en_ligne=True)
    if commune is None:
        try:
            commune = C.chercher_commune(nom) if len(nom) >= 2 else None
        except (SourceIndisponible, ValueError):
            commune = None
    if commune is None:
        st.info("Choisissez une commune dans la liste pour afficher son tableau de bord.")
        _explorer_section()
        return
    ch = _section_ville(commune)
    montpellier = commune.code_insee == CODE_MONTPELLIER
    if montpellier:
        _section_centre_montpellier()
    else:
        st.caption("L'indice de vitalité par rue et par quartier existe pour l'instant pour le centre-ville de "
                   "Montpellier seulement.")
    _rapports(ch, montpellier)
    _explorer_section()


def _explorer_section() -> None:
    st.markdown("##### Explorer les analyses")
    _explorer()
