"""Charte visuelle de l'application : feuille de style, en-têtes de page et modèle de graphiques.

Direction : un observatoire au ton éditorial (presse de données), sur l'identité existante
(terracotta, sable, Montserrat + Open Sans). Signature : la frise d'arcades du logo « Les Arcades »
en tête de chaque page.
"""
import html

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

BRIQUE = "#8A3A20"
TERRACOTTA = "#BB502E"
OCRE = "#E2A24A"
SABLE = "#F6ECE4"
LIGNE = "#E6D7CB"
ENCRE = "#2B2B2B"
GRIS = "#6B6460"
POLICE = "Open Sans, sans-serif"

# Frise : une galerie d'arcades, même tracé que le symbole du logo, répétée horizontalement.
_FRISE_SVG = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='36' height='26' viewBox='0 0 36 26'%3E"
    "%3Cpath fill='%23BB502E' d='M0 26V0h36v26h-6V17a12 12 0 0 0-24 0V26z'/%3E%3C/svg%3E"
)

_FRISE_BLANCHE_SVG = _FRISE_SVG.replace("%23BB502E", "%23FFFFFF")

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Montserrat:wght@600;700;800&family=Open+Sans:ital,wght@0,400;0,600;1,400&display=swap');
:root {{
  --ocm-brique: {BRIQUE}; --ocm-terracotta: {TERRACOTTA}; --ocm-ocre: {OCRE};
  --ocm-sable: {SABLE}; --ocm-ligne: {LIGNE}; --ocm-encre: {ENCRE}; --ocm-gris: {GRIS};
  --ocm-fond: #FFFDFB;
  --ocm-ombre: 0 1px 2px rgba(43, 43, 43, .05), 0 10px 24px -14px rgba(138, 58, 32, .28);
  --ocm-rayon: 6px;
  --ocm-duree: 180ms;
  --ocm-titre: clamp(1.9rem, 1.2rem + 2.2vw, 2.9rem);
}}

/* Typographie */
html, body, p, li, label, input, textarea, button p, [data-testid="stMetricLabel"] p {{ font-family: 'Open Sans', sans-serif; }}
h1, h2, h3, h4, h5, h6, [data-testid="stMetricValue"] {{ font-family: 'Montserrat', sans-serif !important; color: var(--ocm-encre); }}
[data-testid="stAppViewContainer"] {{ background: var(--ocm-fond); }}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stDecoration"] {{ display: none; }}
[data-testid="stMainBlockContainer"] {{ max-width: 1240px; padding-top: 3.6rem; padding-bottom: 2rem; }}

/* En-tête de page : frise d'arcades, surtitre, titre, chapô */
.ocm-entete {{ margin: 0 0 1.6rem; }}
.ocm-frise {{ height: 18px; background: url("{_FRISE_SVG}") repeat-x left bottom / auto 18px; opacity: .92;
  -webkit-mask-image: linear-gradient(90deg, #000 55%, transparent); mask-image: linear-gradient(90deg, #000 55%, transparent); }}
.ocm-entete .ocm-surtitre {{ margin: 1rem 0 .3rem !important; font: 700 .74rem/1.2 'Montserrat', sans-serif; letter-spacing: .16em;
  text-transform: uppercase; color: var(--ocm-terracotta); }}
.ocm-entete h1 {{ margin: 0; padding: 0; font-size: var(--ocm-titre) !important; font-weight: 800 !important;
  line-height: 1.05; letter-spacing: -.02em; color: var(--ocm-brique); text-transform: none; }}
.ocm-entete .ocm-chapo {{ margin: .8rem 0 0 !important; max-width: 62ch; font-size: 1.08rem; line-height: 1.6; color: #4A4542; }}
.ocm-chapo strong {{ color: var(--ocm-encre); }}

/* Titres de section (#####) et sous-sections (######) */
[data-testid="stMarkdownContainer"] h5 {{ margin-top: 1.4rem; padding: .1rem 0 .1rem .75rem; border-left: 4px solid var(--ocm-terracotta);
  font-size: 1.12rem; font-weight: 700; letter-spacing: -.005em; }}
[data-testid="stMarkdownContainer"] h6 {{ margin-top: .9rem; font-size: .78rem; font-weight: 700; letter-spacing: .1em;
  text-transform: uppercase; color: var(--ocm-brique); }}
[data-testid="stMarkdownContainer"] h4 {{ font-weight: 700; color: var(--ocm-brique); }}

/* Indicateurs : cartes blanches, liseré terracotta, légère profondeur */
[data-testid="stMetric"] {{ background: #fff; border: 1px solid var(--ocm-ligne); border-top: 3px solid var(--ocm-terracotta);
  border-radius: var(--ocm-rayon); padding: .9rem 1.05rem .8rem; box-shadow: var(--ocm-ombre);
  transition: transform var(--ocm-duree) ease, box-shadow var(--ocm-duree) ease; }}
[data-testid="stMetric"]:hover {{ transform: translateY(-2px); box-shadow: 0 2px 4px rgba(43,43,43,.06), 0 16px 30px -16px rgba(138,58,32,.4); }}
[data-testid="stMetricLabel"] p {{ font-size: .74rem !important; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: var(--ocm-gris); }}
[data-testid="stMetricValue"] {{ color: var(--ocm-brique); font-weight: 800; letter-spacing: -.02em; }}

/* Accueil : grande carte de l'indice */
.ocm-score {{ position: relative; overflow: hidden; padding: 1.4rem 1.5rem 2.4rem; border-radius: 10px; color: #fff;
  background: linear-gradient(150deg, var(--ocm-terracotta) 0%, var(--ocm-brique) 100%); box-shadow: var(--ocm-ombre); }}
.ocm-score::after {{ content: ""; position: absolute; inset: auto -10% -1px -10%; height: 26px; opacity: .18;
  background: url("{_FRISE_BLANCHE_SVG}") repeat-x left bottom / auto 26px; }}
.ocm-score p {{ margin: 0 !important; color: #fff; }}
.ocm-score .ocm-score-label {{ font: 700 .72rem/1.2 'Montserrat', sans-serif; letter-spacing: .14em; text-transform: uppercase; opacity: .85; }}
.ocm-score .ocm-score-valeur {{ margin-top: .3rem !important; font: 800 clamp(3.4rem, 2.4rem + 3vw, 4.8rem)/1 'Montserrat', sans-serif; letter-spacing: -.04em; }}
.ocm-score-valeur span {{ font-size: .38em; font-weight: 700; letter-spacing: 0; opacity: .75; margin-left: .15em; }}
.ocm-jauge {{ height: 6px; margin: 1rem 0 .8rem; border-radius: 3px; background: rgba(255,255,255,.25); }}
.ocm-jauge span {{ display: block; height: 100%; border-radius: 3px; background: var(--ocm-ocre); }}
.ocm-score .ocm-score-niveau {{ font-size: 1rem; }}
.ocm-score .ocm-score-delta {{ display: inline-block; margin-top: .55rem !important; padding: .15rem .6rem; border-radius: 999px;
  font-size: .85rem; font-weight: 600; background: rgba(255,255,255,.16); }}

/* Accueil : cartes « Explorer les analyses » */
[data-testid="stPageLink"] a {{ padding-left: 0; }}
[data-testid="stPageLink"] a p {{ font-family: 'Montserrat', sans-serif; font-weight: 700; font-size: 1.02rem; color: var(--ocm-brique); }}
[data-testid="stPageLink"] a:hover p {{ color: var(--ocm-terracotta); }}

/* Encadrés, tableaux, onglets */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {{ border-color: var(--ocm-ligne); }}
[data-testid="stDataFrame"] {{ border: 1px solid var(--ocm-ligne); border-radius: var(--ocm-rayon); overflow: hidden; }}
[data-testid="stAlert"] {{ border-radius: var(--ocm-rayon); }}
[data-testid="stCaptionContainer"] {{ color: var(--ocm-gris); }}
.stButton button[kind="primary"], .stDownloadButton button {{ font-family: 'Montserrat', sans-serif; font-weight: 700; letter-spacing: .02em;
  transition: background-color var(--ocm-duree) ease, transform var(--ocm-duree) ease; }}
.stButton button[kind="primary"]:hover {{ background: var(--ocm-brique); border-color: var(--ocm-brique); }}
.stButton button:active, .stDownloadButton button:active {{ transform: translateY(1px); }}
button:focus-visible, a:focus-visible, input:focus-visible {{ outline: 2px solid var(--ocm-ocre) !important; outline-offset: 2px; }}

/* Barre latérale : sable, sections de navigation en petites capitales */
[data-testid="stSidebar"] {{ background: var(--ocm-sable); border-right: 1px solid var(--ocm-ligne); }}
[data-testid="stNavSectionHeader"] {{ font: 700 .68rem/1 'Montserrat', sans-serif !important; letter-spacing: .16em;
  text-transform: uppercase; color: var(--ocm-terracotta) !important; }}
[data-testid="stSidebarNavLink"] {{ border-radius: var(--ocm-rayon); transition: background-color var(--ocm-duree) ease; }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{ background: #fff; box-shadow: inset 3px 0 0 var(--ocm-terracotta); }}
[data-testid="stSidebarNavLink"][aria-current="page"] span {{ color: var(--ocm-brique); font-weight: 700; }}

/* Graphiques : barre d'outils visible seulement au survol */
.js-plotly-plot .modebar-container {{ opacity: 0; transition: opacity var(--ocm-duree) ease; }}
.js-plotly-plot:hover .modebar-container {{ opacity: 1; }}

/* Pied de page */
.ocm-footer {{ margin-top: 3.5rem; padding-top: 1.1rem; border-top: 1px solid var(--ocm-ligne); color: var(--ocm-gris);
  font-size: .85rem; line-height: 1.7; display: flex; flex-wrap: wrap; gap: .3rem 1.4rem; justify-content: space-between; }}
.ocm-footer strong {{ font-family: 'Montserrat', sans-serif; color: var(--ocm-encre); letter-spacing: .02em; }}
.ocm-footer a {{ color: var(--ocm-brique); font-weight: 600; text-decoration: none; border-bottom: 1px solid var(--ocm-ocre); }}
.ocm-footer a:hover, .ocm-footer a:focus-visible {{ color: var(--ocm-terracotta); border-bottom-color: var(--ocm-terracotta); }}

@media (prefers-reduced-motion: reduce) {{
  [data-testid="stMetric"], [data-testid="stSidebarNavLink"] {{ transition: none; }}
  [data-testid="stMetric"]:hover {{ transform: none; }}
}}
@media (max-width: 640px) {{
  [data-testid="stMainBlockContainer"] {{ padding-left: 1rem; padding-right: 1rem; padding-top: 3.4rem; }}
  .ocm-chapo {{ font-size: 1rem; }}
}}
</style>
"""

_MODELE = go.layout.Template(layout=dict(
    font=dict(family=POLICE, color=ENCRE, size=13),
    colorway=[TERRACOTTA, OCRE, "#3F7C8C", "#7A9A4E", BRIQUE, GRIS],
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    hoverlabel=dict(font_family=POLICE, bgcolor="white", bordercolor=LIGNE, font_color=ENCRE),
    xaxis=dict(showgrid=False, linecolor=LIGNE, tickcolor=LIGNE),
    yaxis=dict(gridcolor="#EFE5DC", zeroline=False),
    separators=", ",
))


def appliquer_theme() -> None:
    """Feuille de style de l'application et modèle par défaut de tous les graphiques Plotly."""
    pio.templates["ocm"] = _MODELE
    pio.templates.default = "plotly_white+ocm"
    st.markdown(CSS, unsafe_allow_html=True)


def en_tete(titre: str, chapo: str = "", surtitre: str = "Observatoire du Commerce · Montpellier") -> None:
    """En-tête de page. `chapo` peut contenir **gras** (seul balisage accepté) ; le reste est échappé."""
    texte = html.escape(chapo)
    morceaux = texte.split("**")
    chapo_html = "".join(f"<strong>{m}</strong>" if i % 2 else m for i, m in enumerate(morceaux))
    st.markdown(
        '<header class="ocm-entete"><div class="ocm-frise" aria-hidden="true"></div>'
        f'<p class="ocm-surtitre">{html.escape(surtitre)}</p><h1>{html.escape(titre)}</h1>'
        + (f'<p class="ocm-chapo">{chapo_html}</p>' if chapo else "") + "</header>",
        unsafe_allow_html=True,
    )
