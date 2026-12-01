"""Page d'accueil : le centre-ville en un coup d'œil, puis l'accès aux analyses, sans lancer de recherche."""
import html
from datetime import date

import streamlit as st

import vitalite_data as VD
from explications import nombre
from resume_vitalite import SEUIL_STABLE_PTS, _niveau, chiffres, entier_signe, phrases_essentiel
from ui_theme import en_tete
from vue_vitalite import _bandeau, donnees


def carte_score(indice: float, delta: float | None, niveau: str) -> str:
    """Grande carte de l'indice : valeur sur 100, jauge, niveau et évolution sur un an (HTML)."""
    if delta is None:
        evolution, sens = "", ""
    elif abs(delta) < SEUIL_STABLE_PTS:
        evolution, sens = "stable sur un an", "stable"
    else:
        fleche, sens = ("↑", "hausse") if delta > 0 else ("↓", "baisse")
        evolution = f"{fleche} {abs(delta):.0f} point{'s' if abs(delta) >= 2 else ''} sur un an"
    jauge = max(0.0, min(100.0, float(indice)))
    return (
        '<section class="ocm-score" aria-label="Indice de vitalité du centre-ville">'
        '<p class="ocm-score-label">Indice de vitalité · centre-ville</p>'
        f'<p class="ocm-score-valeur">{indice:.0f}<span>/100</span></p>'
        f'<div class="ocm-jauge" role="img" aria-label="{indice:.0f} sur 100"><span style="width:{jauge:.0f}%"></span></div>'
        f'<p class="ocm-score-niveau">Niveau <strong>{html.escape(niveau)}</strong></p>'
        + (f'<p class="ocm-score-delta ocm-{sens}">{html.escape(evolution)}</p>' if evolution else "")
        + "</section>"
    )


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
    d = donnees()
    if d.historique.empty:
        en_tete("Le commerce du centre-ville", surtitre="Tableau de bord")
        st.info("Les données mensuelles ne sont pas encore collectées.")
        return
    c = chiffres(d, date.today())
    mois = VD.mois_fr(d.dernier_mois)
    en_tete("Le commerce du centre-ville, en un coup d'œil",
            f"Où en est le commerce du **centre-ville de Montpellier** en {mois} : {nombre(c['stock'])} commerces "
            "actifs, suivis chaque mois à partir des données publiques.", surtitre=f"Tableau de bord · {mois}")

    gauche, droite = st.columns([1, 1.65], gap="large")
    gauche.markdown(carte_score(c["indice"], c["delta"], _niveau(c["indice"])), unsafe_allow_html=True)
    with droite:
        st.markdown("##### L'essentiel du mois")
        st.markdown("\n".join(f"- {p}" for p in phrases_essentiel(d, c)[1:]))

    st.markdown("##### Quatre repères sur 12 mois")
    _reperes(c)
    st.markdown("##### Par quartier")
    _bandeau(d, d.indice_du_mois())

    st.markdown("##### Explorer les analyses")
    _explorer()

    note = VD.derniere_note()
    if note:
        st.markdown("##### Rapport du mois")
        st.download_button(f"Télécharger la note de conjoncture ({VD.mois_fr(note.stem[-7:])}, PDF)",
                           note.read_bytes(), file_name=note.name, mime="application/pdf",
                           icon=":material/download:")
    st.caption(f"Données collectées le {VD.date_fr(d.collecte_le)} · Sources : Sirene (INSEE), BODACC, DVF "
               "(data.gouv.fr).")
