"""Page « Classement des villes » : défaillances pour 10 000 habitants, du pire au meilleur élève, et médiane."""
from datetime import date

import streamlit as st

import classement_villes as K
import comparaison as C
import prospection as P
from ui_charts_classement import barres_classement
from ui_theme import en_tete

CACHE_TTL_S = 6 * 3600
AUCUNE = "Aucune"


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def _classement(codes: tuple[str, ...], mois: date) -> list[P.ChiffresProcedures]:
    return K.charger(list(codes), mois)


@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def _code(nom: str) -> str | None:
    try:
        return C.chercher_commune(nom).code_insee
    except Exception:  # noqa: BLE001 — ville introuvable : on le signale sans bloquer la page
        return None


def _codes(villes: list[str]) -> tuple[dict[str, str], list[str]]:
    codes, inconnues = {}, []
    for v in villes:
        code = K.VILLES_DEFAUT.get(v) or _code(v)
        if code:
            codes[v] = code
        else:
            inconnues.append(v)
    return codes, inconnues


def _controles() -> tuple[list[str], str, str | None]:
    villes = st.multiselect(
        "Villes classées", list(K.VILLES_DEFAUT), default=list(K.VILLES_DEFAUT), accept_new_options=True,
        placeholder="Choisir ou taper une ville…",
        help="Retirez une ville d'un clic sur la croix ; tapez un nom absent de la liste puis Entrée pour l'ajouter.",
    )
    c1, c2 = st.columns(2)
    noms = villes or [K.REFERENCE]
    reference = c1.selectbox("Ville de référence (en orange)", noms,
                             index=noms.index(K.REFERENCE) if K.REFERENCE in noms else 0,
                             help="Comparée à la médiane des autres villes, sans peser dans cette médiane.")
    autres = [AUCUNE] + [v for v in noms if v != reference]
    en_avant = c2.selectbox("Ville mise en avant (en rouge)", autres,
                            index=autres.index(K.EN_AVANT_DEFAUT) if K.EN_AVANT_DEFAUT in autres else 0)
    return villes, reference, None if en_avant == AUCUNE else en_avant


def _chiffres_cles(tous: list[P.ChiffresProcedures], code_ref: str, reference: str, mediane: float | None) -> None:
    ref = next((ch for ch in tous if ch.commune.code_insee == code_ref), None)
    c1, c2, c3 = st.columns(3)
    autres = len(tous) - (ref is not None)
    c1.metric("Médiane des autres villes", P._d(mediane) if mediane is not None else "–",
              help=f"Défaillances pour 10 000 habitants, médiane des {autres} villes classées hors {reference}.")
    if ref is None or ref.pour_10000 is None:
        return
    c2.metric(f"Rang de {reference}", f"{K.rang(tous, code_ref)}ᵉ sur {len(tous)}",
              help="1er = le plus de défaillances rapportées à la population.")
    ecart = round(ref.pour_10000 - mediane, 1) if mediane is not None else None
    c3.metric(f"Taux de {reference}", P._d(ref.pour_10000),
              None if ecart is None else f"{ecart:+.1f} par rapport à la médiane".replace(".", ","),
              delta_color="inverse", help="Défaillances pour 10 000 habitants.")


def page() -> None:
    en_tete("Classement des villes",
            "Les défaillances d'entreprises **pour 10 000 habitants**, du pire au meilleur élève, sur les 12 "
            "derniers mois complets, avec la médiane pour situer chaque ville.")
    villes, reference, en_avant = _controles()
    if not villes:
        st.info("Choisissez au moins une ville.", icon=":material/info:")
        return
    codes, inconnues = _codes(villes)
    if inconnues:
        st.warning("Ville introuvable : " + ", ".join(inconnues), icon=":material/warning:")
    if not codes:
        return
    mois = date.today().replace(day=1)
    with st.spinner(f"Récupération des annonces BODACC pour {len(codes)} villes…"):
        tous = _classement(tuple(codes.values()), mois)
    code_ref = codes.get(reference, "")
    mediane = K.mediane_hors(tous, code_ref)

    _chiffres_cles(tous, code_ref, reference, mediane)
    df = K.tableau(tous)
    noms = {code: nom for nom, code in codes.items()}       # nom tel que choisi (ex. « Aix-en-Provence »)
    df["Ville"] = [noms.get(ch.commune.code_insee, ch.commune.nom) for ch in tous]
    st.plotly_chart(barres_classement(df, K.COL_TAUX, mediane, reference, en_avant), width="stretch",
                    config={"displaylogo": False})
    nb_autres = sum(1 for ch in tous if ch.pour_10000 is not None and ch.commune.code_insee != code_ref)
    st.caption(K.legende(tous, mediane, nb_autres, reference, en_avant))

    with st.expander("Tableau détaillé"):
        st.dataframe(df, hide_index=True, width="stretch", column_config={
            K.COL_TAUX: st.column_config.NumberColumn(format="%.1f"),
            K.COL_EVOLUTION: st.column_config.NumberColumn(format="%+.1f %%"),
            "Habitants": st.column_config.NumberColumn(format="localized"),
        })
        st.download_button("Télécharger le classement (CSV)", df.to_csv(index=False, sep=";").encode("utf-8-sig"),
                           f"classement-defaillances-{tous[0].fin:%Y-%m}.csv", mime="text/csv",
                           icon=":material/download:")
    with st.expander("Méthode"):
        st.markdown(
            "- **Défaillances** : ouvertures de liquidation judiciaire, de redressement judiciaire et de sauvegarde "
            "publiées au BODACC (hors avis de dépôt et extraits), pour toutes les entreprises de la commune.\n"
            "- **Période** : les 12 derniers mois complets ; le classement se met à jour chaque mois.\n"
            "- **Population** : population municipale de l'INSEE (API Découpage administratif).\n"
            "- **Médiane** : celle des villes classées, sans la ville de référence, pour que celle-ci se compare "
            "aux autres sans tirer la médiane vers elle.\n"
            "- **Ex æquo** : départagés par le taux exact, avant arrondi.")
