"""Application Streamlit de l'Observatoire du Commerce de Montpellier (pages : voir pages_app.py).

Lancement :  python3 -m streamlit run app.py
"""
import streamlit as st

from pages_app import SECTIONS, afficher
from ui_brand import FAVICON_PNG, LOGO_SYMBOLE_PNG
from ui_theme import appliquer_theme

FOOTER = """
<footer class="ocm-footer">
  <span><strong>Observatoire du Commerce</strong> · Montpellier</span>
  <span>Application développée par
  <a href="https://www.linkedin.com/in/adjenadi/" target="_blank" rel="noopener noreferrer">Akkim Djenadi</a>
  · Données issues de
  <a href="https://www.data.gouv.fr" target="_blank" rel="noopener noreferrer">data.gouv.fr</a>
  et de <a href="https://www.pappers.fr" target="_blank" rel="noopener noreferrer">pappers.fr</a></span>
</footer>
"""

st.set_page_config(page_title="Observatoire du Commerce · Montpellier",
                   page_icon=str(FAVICON_PNG) if FAVICON_PNG.exists() else "🏛️", layout="wide")
appliquer_theme()
# Intégré dans un article (?embed=true&graphique=…) : ni menu ni logo, seulement le graphique demandé.
# Streamlit garde « embed » pour lui (absent de st.query_params) : on se fie au paramètre « graphique ».
INTEGRE = "graphique" in st.query_params
if LOGO_SYMBOLE_PNG.exists() and not INTEGRE:
    st.logo(str(LOGO_SYMBOLE_PNG), size="large")

navigation = st.navigation(SECTIONS, position="hidden" if INTEGRE else "sidebar")
afficher(navigation)
st.markdown(FOOTER, unsafe_allow_html=True)
