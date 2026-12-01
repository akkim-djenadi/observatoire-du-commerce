"""Pages de l'application et leur rangement dans le menu (partagé par app.py et la page d'accueil)."""
import streamlit as st

import vue_accueil
import vue_centre
import vue_chiffres
import vue_comparaison
import vue_installer
import vue_vitalite

ACCUEIL = st.Page(vue_accueil.page, title="Accueil", icon=":material/space_dashboard:", default=True)
DIFFICULTES = st.Page(vue_centre.page, title="Commerces en difficulté", icon=":material/storefront:",
                      url_path="difficultes")
# Les pages à intégrer ou à partager ont chacune leur adresse (ex. /chiffres-cles?embed=true&graphique=indice).
CHIFFRES = st.Page(vue_chiffres.page, title="Chiffres clés", icon=":material/insights:", url_path=vue_chiffres.URL_PAGE)
VITALITE = st.Page(vue_vitalite.page, title="Vitalité des rues", icon=":material/monitor_heart:", url_path="vitalite")
INSTALLER = st.Page(vue_installer.page, title="S'installer", icon=":material/key:", url_path="s-installer")
COMPARER = st.Page(vue_comparaison.page, title="Comparer les villes", icon=":material/compare_arrows:",
                   url_path="comparer")

SECTIONS = {
    "": [ACCUEIL],
    "Le centre-ville": [DIFFICULTES, VITALITE, CHIFFRES],
    "Outils": [INSTALLER, COMPARER],
}
