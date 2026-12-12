"""Affichage du « Dossier Local Commercial » : indicateurs, frise, ventes, procédures, comptes, limites, signalement."""
from datetime import date
from urllib.parse import quote

import requests
import streamlit as st

import ui_histoire as UH
from services.dossier import Dossier
from services.indicateurs import LIBELLES_COMPOSANTES, Indicateurs, Richesse

LIEN = st.column_config.LinkColumn("Annonce", display_text="BODACC")
SIGNALEMENT_MAX = 2000
LIMITES = """
- **Le BODACC en ligne commence en 2008.** Ventes de fonds, procédures et dépôts de comptes antérieurs n'y figurent
  pas ; les exploitants plus anciens viennent du seul registre Sirene.
- **Les dates de fin marquées ≈ sont déduites**, jamais inventées : vente du fonds, radiation de l'entreprise ou
  ouverture de l'exploitant suivant. Sans aucune de ces traces, la fin reste « inconnue » et aucune vacance n'est
  calculée autour.
- **Délai de publication.** Une vente ou un jugement paraît au BODACC quelques jours à quelques semaines après la
  date de l'acte ; la date d'effet affichée est celle de l'acte quand l'annonce la donne.
- **Comptes confidentiels.** Les petites sociétés peuvent déposer leurs comptes sans les rendre publics
  (article L. 232-25 du code de commerce). « Aucun dépôt publié » ne prouve pas l'absence de dépôt : l'annonce a pu
  échapper à la publication en ligne. Les entreprises individuelles ne déposent pas de comptes.
- **Une adresse n'est pas un local.** Un même numéro peut abriter plusieurs boutiques, des étages ou des sièges
  sociaux sans vitrine : la sélection des établissements reste à contrôler.
- **Ce dossier ne remplace ni une visite, ni l'audit du bail, ni les documents comptables du cédant.**
"""


def _ans(valeur: float | None, estimee: bool) -> str:
    if valeur is None:
        return "—"
    return f"{'≈ ' if estimee else ''}{valeur:.1f} ans".replace(".", ",")


def _aide_score(i: Indicateurs) -> str:
    if not i.composantes:
        return "Pas assez de données pour calculer le score."
    lignes = [f"{LIBELLES_COMPOSANTES[k]} : {v:.0f}/100" for k, v in i.composantes.items()]
    return ("Sur 100, à bornes fixes : durée moyenne (0 an → 0, 10 ans et plus → 100, poids 50 %), procédures "
            "par exploitant (0 → 100, 1 et plus → 0, 25 %), part du temps sans exploitant (0 % → 100, 25 % et "
            "plus → 0, 25 %). Une mesure absente est retirée. Composantes utilisées : " + " · ".join(lignes) + ".")


def _grille() -> tuple:
    """Quatre cases en 2 × 2 : lisibles aussi dans une fenêtre étroite (valeurs non tronquées)."""
    haut, bas = st.columns(2), st.columns(2)
    return (*haut, *bas)


def indicateurs(i: Indicateurs) -> None:
    c1, c2, c3, c4 = _grille()
    c1.metric("Durée moyenne d'occupation", _ans(i.duree_moyenne_ans, i.duree_estimee),
              help="Moyenne des exploitants dont la fin est connue ou qui sont en activité. ≈ : au moins une "
                   "date de fin est déduite.")
    c2.metric("Exploitants successifs", i.nb_exploitants,
              help=(f"Rotation : {i.rotation_par_decennie} exploitants par décennie.".replace(".", ",", 1)
                    if i.rotation_par_decennie else "Période observée trop courte pour une rotation."))
    vacance = "—" if i.vacance_moyenne_mois is None else (
        f"{'≈ ' if i.vacance_estimee else ''}{i.vacance_moyenne_mois:.1f} mois".replace(".", ","))
    c3.metric("Délai moyen de vacance", vacance,
              help="Calculé seulement entre deux exploitants dont les dates encadrent la période.")
    c4.metric("Score de stabilité", "—" if i.stabilite is None else f"{i.stabilite:.0f}/100",
              help=_aide_score(i))


def richesse(r: Richesse) -> None:
    c1, c2, c3, c4 = _grille()
    c1.metric("Exploitants retrouvés", r.nb_exploitants)
    c2.metric("Ventes du fonds", r.nb_cessions, help=f"Dont {r.nb_cessions_avec_prix} avec le prix publié.")
    c3.metric("Exercices aux comptes publiés", r.nb_exercices_publies,
              help=f"Et {r.nb_exercices_confidentiels} déposés sous confidentialité.")
    c4.metric("Procédures collectives", r.nb_procedures)
    st.caption(f"Prix publié pour {r.nb_cessions_avec_prix} vente(s) sur {r.nb_cessions} · "
               f"{r.nb_exercices_confidentiels} exercice(s) déposé(s) sous confidentialité.")


def _exploitants(d: Dossier, aujourdhui: date) -> None:
    st.subheader("Exploitants successifs")
    if not d.exploitants:
        st.info("Aucun établissement retenu pour ce local : revenez à l'aperçu pour en sélectionner.")
        return
    st.plotly_chart(UH.frise(list(d.exploitants), list(d.vacances), aujourdhui), width="stretch")
    st.caption("≈ et hachures : date de fin déduite (vente du fonds, radiation ou arrivée du successeur). "
               "Losange : fermeture sans date publiée.")
    st.dataframe(UH.tableau_exploitants(list(d.exploitants), aujourdhui), hide_index=True, width="stretch")
    for x in (x for x in d.exploitants if x.verification):
        st.badge(f"Vérifié terrain : {x.etab.libelle} ({x.verification.date_verification})",
                 icon=":material/verified:", color="green")
    if d.vacances:
        st.markdown("**Périodes sans exploitant connu**")
        st.dataframe(UH.tableau_vacances(list(d.vacances)), hide_index=True, width="stretch")


def _cessions(d: Dossier) -> None:
    st.subheader("Ventes du fonds de commerce")
    if not d.cessions:
        st.caption("Aucune vente du fonds publiée au BODACC pour ce local depuis 2008.")
        return
    fig = UH.graphique_prix(list(d.cessions))
    if fig:
        st.plotly_chart(fig, width="stretch")
    st.dataframe(UH.tableau_cessions(list(d.cessions)), hide_index=True, width="stretch",
                 column_config={"Annonce": LIEN})
    st.caption("≈ : date de l'acte absente de l'annonce, date de parution affichée à la place.")


def _procedures(d: Dossier) -> None:
    st.subheader("Procédures collectives")
    if not d.procedures:
        st.caption("Aucune procédure collective publiée pour les exploitants de ce local pendant leur occupation.")
        return
    st.dataframe(UH.tableau_procedures(list(d.procedures)), hide_index=True, width="stretch",
                 column_config={"Annonce": LIEN})
    if any(p.multi_sites for p in d.procedures):
        st.caption("Une procédure d'une société à plusieurs sites vise toute la société, pas forcément ce local.")


def _comptes(d: Dossier, avec_pappers: bool) -> None:
    st.subheader("Comptes des exploitants")
    if not d.exercices:
        st.caption("Aucun exercice clos pendant l'occupation du local depuis 2008.")
        return
    noms = {x.etab.siren: x.etab.libelle + (f" · {x.etab.nb_etablissements} sites" if x.etab.nb_etablissements > 1
                                            else "") for x in d.exploitants}
    ordre = list(dict.fromkeys(x.etab.siren for x in d.exploitants))
    c1, c2 = st.columns(2)
    for zone, mesure, titre in ((c1, "ca", "Chiffre d'affaires publié"), (c2, "resultat", "Résultat net publié")):
        zone.markdown(f"**{titre}**")
        fig = UH.graphique_exercices(list(d.exercices), noms, ordre, mesure)
        if fig:
            zone.plotly_chart(fig, width="stretch")
        else:
            zone.caption("Aucun montant publié.")
    st.dataframe(UH.tableau_exercices(list(d.exercices), noms), hide_index=True, width="stretch")
    chaines = sorted({noms[x.etab.siren] for x in d.exploitants if x.etab.nb_etablissements > 1})
    if chaines:
        st.caption("Les comptes sont ceux de l'entreprise entière. Pour une entreprise à plusieurs sites ("
                   + ", ".join(chaines) + "), ils ne disent rien de l'activité de ce local.")
    for erreur in d.erreurs_pappers:
        st.warning(erreur, icon=":material/key:")
    if not avec_pappers:
        st.caption("Sans clé Pappers, les montants se limitent au dernier exercice publié par entreprise ; le "
                   "statut de dépôt de chaque exercice vient du BODACC C.")


def dossier(d: Dossier, aujourdhui: date, avec_pappers: bool) -> None:
    indicateurs(d.indicateurs)
    _exploitants(d, aujourdhui)
    _cessions(d)
    _procedures(d)
    _comptes(d, avec_pappers)


def limites() -> None:
    with st.expander("Limites des registres publics", icon=":material/info:"):
        st.markdown(LIMITES)


def mailto(destinataire: str, sujet: str, corps: str) -> str:
    return f"mailto:{destinataire}?subject={quote(sujet)}&body={quote(corps)}"


def _envoyer_webhook(url: str, contenu: dict[str, str]) -> bool:
    if not url.startswith("https://"):
        return False
    try:
        requests.post(url, json=contenu, timeout=10).raise_for_status()
    except requests.RequestException:
        return False
    return True


def signalement(libelle: str, secrets: dict) -> None:
    """Formulaire d'erreur : webhook si configuré, sinon courriel prérempli vers SIGNALEMENT_EMAIL."""
    with st.expander("Signaler une erreur dans ce dossier", icon=":material/flag:"):
        with st.form(f"signalement_{libelle}"):
            quoi = st.text_area("Ce qui est inexact", max_chars=SIGNALEMENT_MAX,
                                placeholder="Ex. : la boulangerie a fermé en 2019, pas en 2021.")
            source = st.text_input("Comment le savez-vous ? (facultatif)", max_chars=300,
                                   placeholder="Ex. : je suis le bailleur, constat sur place…")
            envoye = st.form_submit_button("Préparer le signalement", icon=":material/send:")
        if not envoye:
            return
        if not quoi.strip():
            st.warning("Décrivez l'erreur avant d'envoyer.")
            return
        contenu = {"local": libelle, "erreur": quoi.strip(), "source": source.strip(),
                   "date": date.today().isoformat()}
        webhook = str(secrets.get("SIGNALEMENT_WEBHOOK_URL") or "")
        if webhook and _envoyer_webhook(webhook, contenu):
            st.success("Signalement transmis à l'Observatoire du Commerce. Merci !")
            return
        email = str(secrets.get("SIGNALEMENT_EMAIL") or "")
        if email:
            corps = f"Local : {libelle}\n\nErreur : {contenu['erreur']}\n\nSource : {contenu['source'] or '—'}"
            st.link_button("Ouvrir ma messagerie avec le signalement", mailto(email, f"Erreur · {libelle}", corps),
                           icon=":material/mail:")
        else:
            st.info("Aucune adresse de signalement n'est configurée pour le moment : notez l'erreur et "
                    "transmettez-la directement à l'Observatoire du Commerce.")
