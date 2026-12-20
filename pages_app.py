"""Pages de l'application et leur rangement dans le menu (partagé par app.py et la page d'accueil)."""
import logging

import streamlit as st

import vue_accueil
import vue_centre
import vue_chiffres
import vue_classement
import vue_comparaison
import vue_foncier
import vue_installer
import vue_pouvoir_achat
import vue_vitalite
from pages import histoire_commerce

ACCUEIL = st.Page(vue_accueil.page, title="Accueil", icon=":material/space_dashboard:", default=True)
DIFFICULTES = st.Page(vue_centre.page, title="Commerces en difficulté", icon=":material/storefront:",
                      url_path="difficultes")
# Les pages à intégrer ou à partager ont chacune leur adresse (ex. /chiffres-cles?embed=true&graphique=indice).
CHIFFRES = st.Page(vue_chiffres.page, title="Chiffres clés", icon=":material/insights:", url_path=vue_chiffres.URL_PAGE)
VITALITE = st.Page(vue_vitalite.page, title="Vitalité des rues", icon=":material/monitor_heart:", url_path="vitalite")
INSTALLER = st.Page(vue_installer.page, title="S'installer", icon=":material/key:", url_path="s-installer")
FONCIER = st.Page(vue_foncier.page, title="Foncier commercial", icon=":material/apartment:", url_path="foncier")
HISTOIRE = st.Page(histoire_commerce.page, title="Histoire du Commerce", icon=":material/history:",
                   url_path="histoire-commerce")
COMPARER = st.Page(vue_comparaison.page, title="Comparer les villes", icon=":material/compare_arrows:",
                   url_path="comparer")
CLASSEMENT = st.Page(vue_classement.page, title="Classement des villes", icon=":material/leaderboard:",
                     url_path="classement")
POUVOIR_ACHAT = st.Page(vue_pouvoir_achat.page, title="Pouvoir d'achat local", icon=":material/payments:",
                        url_path="pouvoir-achat")

SECTIONS = {
    "": [ACCUEIL],
    "Le centre-ville": [DIFFICULTES, VITALITE, CHIFFRES],
    "Outils": [INSTALLER, FONCIER, HISTOIRE, COMPARER, CLASSEMENT, POUVOIR_ACHAT],
}

MESSAGE_ERREUR = ("Cette page a rencontré un problème inattendu. Réessayez dans un instant ; s'il persiste, "
                  "signalez-le à l'Observatoire du Commerce.")


def afficher(navigation) -> None:
    """Lance la page choisie ; une erreur imprévue donne un message clair au visiteur et le détail au journal.

    st.rerun() et st.stop() ne sont pas interceptés : ils dérivent de BaseException, pas d'Exception.
    """
    try:
        navigation.run()
    except Exception:  # noqa: BLE001 — dernier filet : pas de trace technique devant le public
        logging.getLogger("app").exception("Erreur dans la page « %s »", getattr(navigation, "title", "?"))
        st.error(MESSAGE_ERREUR, icon=":material/error:")
