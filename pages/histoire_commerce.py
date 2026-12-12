"""Page « Histoire du Commerce » : l'histoire d'un local commercial, de la recherche au dossier.

Parcours (st.session_state) : recherche (adresse, enseigne ou SIRET) → aperçu (local d'angle, choix des
établissements, richesse des données) → dossier. Les appels aux registres sont mis en cache 24 h ; « Actualiser
le dossier » change le jeton du local, ce qui force de nouveaux appels pour ce local seulement.
"""
import json
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

import streamlit as st

from config import CODE_COMMUNE
from http_client import SourceIndisponible
from pages import histoire_affichage as A
from services import ban_client, bodacc_client, cle_local, pappers_client, sirene_client
from services.ban_client import AdresseBan
from services.bodacc_client import AnnoncesSiren, Cession
from services.dossier import Dossier, construire
from services.reconciliation import Verification, est_commerce, lire_verifications
from services.sirene_client import Etablissement
from ui_theme import en_tete

CACHE_TTL_S = 86_400
FICHIER_VERIFICATIONS = Path(__file__).resolve().parent.parent / "data" / "verifications_terrain.json"
SURTITRE = "Observatoire du Commerce · Histoire du Commerce"
ADRESSE, NOM, NUMERO = "Adresse", "Enseigne ou société", "SIRET ou SIREN"
LOCAUX_MAX = 4
ETAT = "hc"   # préfixe des clés de session de la page


@dataclass(frozen=True)
class Registres:
    etablissements: tuple[Etablissement, ...]
    cessions_rue: tuple[Cession, ...]
    horodatage: str


# --- Session --------------------------------------------------------------------------------------------
def _etat() -> dict:
    return st.session_state.setdefault(ETAT, {"etape": "recherche", "adresse": None, "angles": [], "cible": "",
                                              "jetons": {}})


def _aller(etape: str, **valeurs) -> None:
    _etat().update(etape=etape, **valeurs)
    st.rerun()


def _jeton(adresse: AdresseBan) -> int:
    return _etat()["jetons"].get(adresse.id_ban, 0)


def _secrets() -> dict:
    try:
        return dict(st.secrets)
    except Exception:  # noqa: BLE001 — sans secrets.toml, Streamlit lève sa propre erreur : cas normal
        return {}


# --- Données --------------------------------------------------------------------------------------------
@st.cache_data(ttl=CACHE_TTL_S, show_spinner=False)
def _registres(adresses: tuple[AdresseBan, ...], jeton: int) -> Registres:
    """Établissements à ces adresses et ventes de fonds de leurs rues, avec l'heure de l'interrogation."""
    etabs: dict[str, Etablissement] = {}
    cessions: list[Cession] = []
    for a in adresses:
        for e in sirene_client.etablissements_a_adresse(a.numero, a.rue, a.code_insee, jeton):
            etabs.setdefault(e.siret, e)
    for rue, cp in dict.fromkeys((a.rue, a.code_postal) for a in adresses):
        cessions.extend(bodacc_client.cessions_dans_la_rue(rue, cp, jeton))
    ordonnes = sorted(etabs.values(), key=lambda e: (e.date_creation or "9999", e.siret))
    return Registres(tuple(ordonnes), tuple(cessions), datetime.now().strftime("%d/%m/%Y à %H:%M"))


@st.cache_data(ttl=300, show_spinner=False)
def _verifications(version: float) -> dict[str, Verification]:
    """`version` (date du fichier) : une correction enregistrée est prise en compte sans attendre."""
    try:
        return lire_verifications(json.loads(FICHIER_VERIFICATIONS.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def _verifs() -> dict[str, Verification]:
    version = FICHIER_VERIFICATIONS.stat().st_mtime if FICHIER_VERIFICATIONS.exists() else 0.0
    return _verifications(version)


def _dossier(adresses: tuple[AdresseBan, ...], reg: Registres, sirets: list[str], jeton: int,
             avec_pappers: bool) -> Dossier:
    etabs = [e for e in reg.etablissements if e.siret in sirets]
    sirens = list(dict.fromkeys(e.siren for e in etabs))
    annonces: dict[str, AnnoncesSiren] = {s: bodacc_client.annonces_siren(s, jeton) for s in sirens}
    cle = pappers_client.cle_api(_secrets()) if avec_pappers else ""
    pappers = {s: pappers_client.comptes(s, cle, jeton) for s in sirens} if cle else {}
    cles = tuple(cle_local.cle(a.numero, a.voie) for a in adresses)
    return construire(cles if len(cles) > 1 else cles[0], etabs, list(reg.cessions_rue), annonces, pappers,
                      _verifs(), date.today())


def _adresse_de(e: Etablissement) -> AdresseBan | None:
    trouvees = ban_client.chercher(e.adresse, 1)
    return trouvees[0] if trouvees else None


# --- Étape 1 : recherche --------------------------------------------------------------------------------
def _etiquette(e: Etablissement) -> str:
    etat = "en activité" if e.actif else "fermé"
    return f"{e.libelle} — {e.adresse.title()} ({etat}, NAF {e.naf or '?'})"


def _choisir_etablissement(etabs: list[Etablissement]) -> None:
    if not etabs:
        st.info("Aucun établissement trouvé.")
        return
    e = st.selectbox("Établissement", etabs, format_func=_etiquette)
    if st.button("Voir l'histoire de ce local", type="primary", icon=":material/history:"):
        adresse = _adresse_de(e)
        if adresse is None or not adresse.est_numerotee:
            st.error("L'adresse de cet établissement n'a pas été reconnue par la Base Adresse Nationale.")
            return
        _aller("apercu", adresse=adresse, angles=[], cible=e.siret)


def _recherche() -> None:
    en_tete("Histoire du Commerce",
            "Qui a occupé ce local, combien de temps, à quel prix le fonds a-t-il été vendu, avec quelles "
            "difficultés ? Retrouvez l'histoire d'un local commercial à partir de son **adresse**, de son "
            "**enseigne** ou de son **SIRET**, d'après les registres publics.", surtitre=SURTITRE)
    mode = st.segmented_control("Chercher par", [ADRESSE, NOM, NUMERO], default=ADRESSE, key="hc_mode")
    try:
        if mode == NOM:
            texte = st.text_input("Enseigne ou nom de la société", placeholder="Ex. : Brioche Dorée")
            local = st.toggle("Montpellier uniquement", value=True)
            if len(texte.strip()) >= 3:
                _choisir_etablissement(sirene_client.rechercher_nom(texte, CODE_COMMUNE if local else ""))
        elif mode == NUMERO:
            texte = st.text_input("SIRET (14 chiffres) ou SIREN (9 chiffres)", placeholder="Ex. : 797 903 127 00026")
            if texte.strip():
                _choisir_etablissement(sirene_client.rechercher_numero(texte))
        else:
            texte = st.text_input("Adresse du local", placeholder="Ex. : 7 rue de la Loge, Montpellier")
            if len(texte.strip()) >= 4:
                suggestions = ban_client.chercher(texte)
                if not suggestions:
                    st.info("Adresse non reconnue : précisez le numéro, la rue et la commune.")
                    return
                adresse = st.selectbox("Adresse reconnue (Base Adresse Nationale)", suggestions,
                                       format_func=lambda a: a.libelle)
                if st.button("Voir l'histoire de ce local", type="primary", icon=":material/history:"):
                    _aller("apercu", adresse=adresse, angles=[], cible="")
    except ValueError as exc:
        st.error(str(exc))
    except SourceIndisponible:
        st.error("Le service de recherche ne répond pas pour le moment. Réessayez dans un instant.")


# --- Étape 2 : aperçu -----------------------------------------------------------------------------------
def _navigation(adresse: AdresseBan | None = None) -> None:
    """Boutons de navigation ; avec `adresse` (étape dossier) : retour à l'aperçu et actualisation du dossier."""
    with st.container(horizontal=True):
        if adresse and st.button("Aperçu", icon=":material/arrow_back:"):
            _aller("apercu")
        if st.button("Nouvelle recherche", icon=":material/search:"):
            _aller("recherche", adresse=None, angles=[], cible="")
        if adresse and st.button("Actualiser le dossier", icon=":material/refresh:",
                                 help="Interroge à nouveau les registres pour ce local (sinon conservés 24 h)."):
            jetons = _etat()["jetons"]
            jetons[adresse.id_ban] = jetons.get(adresse.id_ban, 0) + 1
            st.rerun()


def _angle(adresse: AdresseBan) -> None:
    """Local d'angle : propose d'ajouter l'adresse de la rue adjacente, sous laquelle il est peut-être immatriculé."""
    try:
        voisins = ban_client.voisins_angle(adresse, _jeton(adresse))
    except SourceIndisponible:
        return
    if not voisins:
        return
    angles: list[AdresseBan] = _etat()["angles"]
    noms = ", ".join(f"{v.libelle} ({v.distance_m} m)" for v in voisins)
    st.warning(f"Ce local est peut-être à l'angle d'une autre rue : {noms}. Un commerce d'angle est souvent "
               "immatriculé sous l'autre adresse.", icon=":material/turn_right:")
    for v in voisins[:3]:
        inclus = next((a for a in angles if a.rue == v.rue), None)
        if inclus and st.button(f"Retirer le {inclus.libelle}", key=f"hc_retirer_{v.rue}"):
            _aller("apercu", angles=[a for a in angles if a != inclus])
        if not inclus and st.button(f"Chercher aussi au {v.libelle}", key=f"hc_angle_{v.rue}",
                                    icon=":material/add_location_alt:"):
            trouvee = ban_client.chercher(v.libelle, 1)
            if trouvee:
                _aller("apercu", angles=angles + [trouvee[0]])


def _selections(reg: Registres, cle_page: str) -> list[list[str]]:
    """Établissements retenus pour chaque local du numéro (un seul local par défaut)."""
    nb = st.radio("Boutiques à cette adresse", range(1, LOCAUX_MAX + 1), horizontal=True, key=f"hc_nb_{cle_page}",
                  format_func=lambda n: "Une seule" if n == 1 else str(n),
                  help="Si le numéro abrite plusieurs boutiques, répartissez les établissements entre elles : "
                       "un dossier par boutique.")
    par_siret = {e.siret: e for e in reg.etablissements}
    cible = _etat()["cible"]
    defaut = [e.siret for e in reg.etablissements if est_commerce(e.naf) or e.siret == cible]
    choix = []
    for i in range(nb):
        choix.append(st.multiselect(
            "Établissements qui ont occupé le local" if nb == 1 else f"Boutique {i + 1}", list(par_siret),
            default=defaut if i == 0 else [], format_func=lambda s: _etiquette(par_siret[s]),
            key=f"hc_sel_{cle_page}_{i}",
            help="Présélection : activités commerciales (codes NAF actuels et d'avant 2008). Les SCI, sièges "
                 "sociaux et professions libérales du même immeuble sont écartés ; ajoutez-les si besoin."))
    return choix


def _apercu(adresse: AdresseBan) -> None:
    adresses = (adresse, *_etat()["angles"])
    en_tete(" + ".join(a.libelle for a in adresses), "Aperçu : ce que les registres publics disent de ce local "
            "avant d'ouvrir le dossier.", surtitre=SURTITRE)
    _navigation()
    _angle(adresse)
    with st.spinner("Interrogation du registre Sirene et du BODACC…"):
        reg = _registres(adresses, _jeton(adresse))
    if not reg.etablissements:
        st.info("Aucun établissement immatriculé à cette adresse dans le registre Sirene.")
        return
    st.caption(f"{len(reg.etablissements)} établissement(s) immatriculé(s) à cette adresse depuis l'origine du "
               f"registre · registres interrogés le {reg.horodatage}.")
    choix = _selections(reg, adresse.id_ban)
    with st.spinner("Lecture des annonces BODACC des exploitants…"):
        dossiers = [_dossier(adresses, reg, sirets, _jeton(adresse), avec_pappers=False) for sirets in choix]
    for i, d in enumerate(dossiers):
        if len(dossiers) > 1:
            st.markdown(f"**Boutique {i + 1}**")
        A.richesse(d.richesse)
    if pappers_client.cle_api(_secrets()):
        st.caption("Le dossier sera complété par Pappers (historique des comptes) : une requête par exploitant.")
    if st.button("Ouvrir le dossier", type="primary", icon=":material/folder_open:",
                 disabled=not any(choix)):
        _aller("dossier", selections=choix)


# --- Étape 3 : dossier ----------------------------------------------------------------------------------
def _comparaison(dossiers: list[Dossier]) -> None:
    lignes = [{"Boutique": i + 1, "Exploitants": d.indicateurs.nb_exploitants,
               "Durée moyenne (ans)": d.indicateurs.duree_moyenne_ans, "Ventes du fonds": len(d.cessions),
               "Procédures": d.indicateurs.nb_procedures, "Stabilité /100": d.indicateurs.stabilite}
              for i, d in enumerate(dossiers)]
    st.dataframe(lignes, hide_index=True, width="stretch")


def _dossier_page(adresse: AdresseBan) -> None:
    adresses = (adresse, *_etat()["angles"])
    libelle = " + ".join(a.libelle for a in adresses)
    en_tete("Dossier du local", libelle, surtitre=SURTITRE)
    _navigation(adresse)
    reg = _registres(adresses, _jeton(adresse))
    avec_pappers = bool(pappers_client.cle_api(_secrets()))
    with st.spinner("Assemblage du dossier…"):
        dossiers = [_dossier(adresses, reg, s, _jeton(adresse), avec_pappers)
                    for s in _etat().get("selections", []) if s]
    st.caption(f"Registres interrogés le {reg.horodatage} (données conservées 24 h) · sources : registre Sirene "
               "(API Recherche d'entreprises), BODACC, Base Adresse Nationale" + (", Pappers" if avec_pappers else ""))
    if not dossiers:
        st.info("Aucun établissement sélectionné : revenez à l'aperçu.")
        return
    if len(dossiers) == 1:
        A.dossier(dossiers[0], date.today(), avec_pappers)
    else:
        _comparaison(dossiers)
        for onglet, d in zip(st.tabs([f"Boutique {i + 1}" for i in range(len(dossiers))]), dossiers):
            with onglet:
                A.dossier(d, date.today(), avec_pappers)
    A.limites()
    A.signalement(libelle, _secrets())


def page() -> None:
    etat = _etat()
    adresse: AdresseBan | None = etat["adresse"]
    try:
        if etat["etape"] == "recherche" or adresse is None:
            _recherche()
        elif etat["etape"] == "apercu":
            _apercu(adresse)
        else:
            _dossier_page(adresse)
    except SourceIndisponible:
        st.error("Un registre public ne répond pas pour le moment (Sirene, BODACC ou Base Adresse Nationale). "
                 "Réessayez dans un instant.", icon=":material/cloud_off:")
