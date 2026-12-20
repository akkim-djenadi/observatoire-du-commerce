"""Page « Pouvoir d'achat local » : les communes les plus aisées autour d'une ville, et la place de la ville."""
import pandas as pd
import streamlit as st

import pouvoir_achat as PA
from http_client import SourceIndisponible
from ui_charts_pouvoir_achat import barres_pouvoir_achat
from ui_theme import en_tete
from ui_ville import choisir_commune

CACHE_TTL_S = 24 * 3600
TAILLES = {"Toutes les communes": 0, "Plus de 1 000 habitants": 1_000, "Plus de 5 000 habitants": 5_000,
           "Plus de 10 000 habitants": 10_000}


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def _analyse(code: str, rayon_km: int, population_min: int) -> PA.Diagnostic:
    return PA.analyser(code, rayon_km, PA.TOP_DEFAUT, population_min)


def _n(x: float) -> str:
    return f"{x:,.0f}".replace(",", " ")


def _tableau(d: PA.Diagnostic) -> pd.DataFrame:
    return pd.DataFrame([{
        "Rang": i, "Commune": c.lieu.nom, "Département": c.lieu.departement, "Distance (km)": c.distance_km,
        "Habitants": c.lieu.population, "Revenu médian (€ par an)": c.revenu,
        f"Écart avec {d.ville.nom} (%)": c.ecart_pct,
    } for i, c in enumerate(d.top, 1)])


def _chiffres_cles(d: PA.Diagnostic) -> None:
    c1, c2, c3 = st.columns(3)
    c1.metric("Revenu médian", f"{_n(d.revenu_ville)} €" if d.revenu_ville else "Non publié",
              help=f"Niveau de vie médian à {d.ville.nom}, par an (INSEE).")
    if d.rang is None:
        return
    c2.metric(f"Rang de {d.ville.nom}", f"{d.rang}ᵉ sur {d.nb_classees}",
              help=f"Parmi les communes à moins de {d.rayon_km} km dont l'INSEE publie le revenu ; 1er = la plus aisée.")
    c3.metric("Habitants plus aisés", _n(d.habitants_plus_aises),
              help=f"Population des {d.communes_plus_aisees} communes à moins de {d.rayon_km} km au revenu médian plus élevé.")


def page() -> None:
    en_tete("Pouvoir d'achat local",
            "Les **communes les plus aisées** autour de votre ville, et la place de votre ville parmi elles : "
            "une clientèle à portée de voiture, qui vient en centre-ville s'il reste facile d'accès.")
    nom, commune = choisir_commune(cle="pouvoir_achat", en_ligne=True)
    c1, c2 = st.columns(2)
    rayon = c1.slider("Rayon (km, à vol d'oiseau)", 10, 100, PA.RAYON_DEFAUT_KM, step=5)
    taille = c2.selectbox("Communes prises en compte", list(TAILLES),
                          help="Écarter les plus petites communes concentre le classement sur les bassins de clientèle.")
    if commune is None:
        st.info("Choisissez une commune pour lancer l'analyse.", icon=":material/info:")
        return
    try:
        with st.spinner(f"Revenus INSEE des communes à moins de {rayon} km de {nom}…"):
            d = _analyse(commune.code_insee, rayon, TAILLES[taille])
    except SourceIndisponible:
        st.error("L'INSEE ou l'API des communes ne répond pas pour le moment. Réessayez dans un instant.",
                 icon=":material/cloud_off:")
        return
    except ValueError as erreur:
        st.warning(str(erreur), icon=":material/warning:")
        return

    _chiffres_cles(d)
    st.markdown(f"> {d.argumentaire()}")
    if not d.top:
        return
    st.markdown(f"###### Top {len(d.top)} des communes les plus aisées à moins de {rayon} km")
    st.plotly_chart(barres_pouvoir_achat(d), width="stretch", config={"displaylogo": False})
    st.caption(f"Niveau de vie médian {d.annee} (INSEE, Filosofi), en euros par an. Distances à vol d'oiseau entre "
               "les centres des communes."
               + (f" {d.sans_donnee} communes du rayon n'ont pas de revenu publié (secret statistique)."
                  if d.sans_donnee else ""))
    df = _tableau(d)
    with st.expander("Tableau détaillé"):
        st.dataframe(df, hide_index=True, width="stretch", column_config={
            "Habitants": st.column_config.NumberColumn(format="localized"),
            "Revenu médian (€ par an)": st.column_config.NumberColumn(format="localized"),
            f"Écart avec {d.ville.nom} (%)": st.column_config.NumberColumn(format="%+.1f %%"),
        })
        st.download_button("Télécharger le top (CSV)", df.to_csv(index=False, sep=";").encode("utf-8-sig"),
                           f"pouvoir-achat-{commune.code_insee}-{rayon}km.csv", mime="text/csv",
                           icon=":material/download:")
    with st.expander("Méthode"):
        st.markdown(
            "- **Revenu** : niveau de vie médian de l'INSEE (dispositif Filosofi), c'est-à-dire le revenu disponible "
            "par unité de consommation, après impôts et prestations sociales. C'est la mesure de référence du pouvoir "
            "d'achat ; l'INSEE ne publie plus de revenu fiscal déclaré à la commune.\n"
            "- **Rayon** : distance à vol d'oiseau entre le centre de chaque commune et celui de la ville choisie.\n"
            "- **Communes sans revenu** : l'INSEE ne publie pas les communes trop petites (secret statistique) ; "
            "elles ne sont pas classées.\n"
            "- **Habitants plus aisés** : population municipale des communes du rayon dont le revenu médian dépasse "
            "celui de la ville.\n"
            "- **Sources** : API Melodi de l'INSEE et API Découpage administratif (geo.api.gouv.fr).")
