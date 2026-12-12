"""Réconciliation du module Histoire du Commerce : chronologie, vacance, cessions, procédures, comptes, score."""
from dataclasses import replace
from datetime import date

import pytest

from services import dossier, indicateurs, reconciliation as rec
from services.bodacc_client import AnnoncesSiren, AvisProcedure, Cession, DepotComptes, Radiation
from services.pappers_client import ComptesPappers, ExercicePappers
from services.sirene_client import Etablissement

AUJOURDHUI = date(2026, 12, 11)
CLE = "7|RUE DE LA LOGE"


def _etab(siren, creation, fermeture="", actif=False, naf="56.10C", nb=1, nature="5710", siege=True):
    return Etablissement(
        siret=f"{siren}00011", siren=siren, nic="00011", nom=f"SOC {siren}", enseigne="", naf=naf,
        adresse="7 RUE DE LA LOGE 34000 MONTPELLIER", cle=CLE, actif=actif, date_creation=creation,
        date_fermeture=fermeture, est_siege=siege, nb_etablissements=nb, nature_juridique=nature, dirigeants=(),
        ca=None, resultat_net=None, annee_finances="", latitude=None, longitude=None)


def _cession(cedant, acquereur, effet, parution=None, prix=100000.0, cles=(CLE,), id_="V", rectifie=""):
    return Cession(id=id_, rectifie=rectifie, date_parution=parution or effet, date_effet=effet,
                   date_effet_publiee=True, categorie="Vente", prix=prix, acquereur=f"SOC {acquereur}",
                   siren_acquereur=acquereur, cedant=f"SOC {cedant}", siren_cedant=cedant, activite="",
                   adresse="7 Rue de la Loge", cles=cles, url="")


def _avis(siren, type_, jugement, id_="P", rectifie="", parution=None):
    return AvisProcedure(id=id_, rectifie=rectifie, siren=siren, nom=f"SOC {siren}",
                         date_parution=parution or jugement, date_jugement=jugement, nature=type_, type=type_,
                         adresse_siege="", complement="", url="")


# --- Commerce ou pas --------------------------------------------------------------------------------------
@pytest.mark.parametrize("naf, attendu", [("56.10C", True), ("47.71Z", True), ("52.3E", True), ("55.3A", True),
                                          ("68.20B", False), ("86.22C", False), ("", False)])
def test_commerce_selon_le_code_naf_actuel_ou_ancien(naf, attendu):
    assert rec.est_commerce(naf) is attendu


# --- Chronologie et dates de fin --------------------------------------------------------------------------
def test_fin_inscrite_au_registre_n_est_pas_estimee():
    [x] = rec.chronologie([_etab("111111111", "2010-01-01", "2015-06-30")], [], [])
    assert (x.fin, x.fin_source, x.fin_estimee) == ("2015-06-30", rec.SOURCE_REGISTRE, False)


def test_fin_deduite_de_la_vente_du_fonds():
    a, b = _etab("111111111", "2010-01-01"), _etab("222222222", "2016-03-01", actif=True)
    xa, xb = rec.chronologie([b, a], [_cession("111111111", "222222222", "2016-02-15")], [])
    assert (xa.fin, xa.fin_source, xa.fin_estimee) == ("2016-02-15", rec.SOURCE_CESSION, True)
    assert xb.en_activite


def test_vente_d_un_autre_magasin_de_la_chaine_ne_clot_pas_ce_local():
    chaine = _etab("111111111", "2010-01-01", actif=True, nb=300)
    ailleurs = _cession("111111111", "222222222", "2016-02-15", cles=("3|RUE FOCH",))
    [x] = rec.chronologie([chaine], [ailleurs], [])
    assert x.en_activite


def test_vente_publiee_avant_la_mise_a_jour_du_registre():
    chaine = _etab("111111111", "2001-01-01", actif=True, nb=300)
    ici = _cession("111111111", "222222222", "2026-11-30")
    [x] = rec.chronologie([chaine], [ici], [])
    assert (x.fin, x.fin_source, x.fin_estimee, x.en_activite) == ("2026-11-30", rec.SOURCE_CESSION, True, False)


def test_fin_deduite_de_la_radiation_seulement_pour_une_entreprise_mono_site():
    mono, multi = _etab("111111111", "2010-01-01"), _etab("333333333", "2010-01-01", nb=40)
    radiations = [Radiation("111111111", "2014-05-02"), Radiation("333333333", "2014-05-02")]
    [x] = rec.chronologie([mono], [], radiations)
    assert (x.fin, x.fin_source) == ("2014-05-02", rec.SOURCE_RADIATION)
    [y] = rec.chronologie([multi], [], radiations)
    assert y.fin_inconnue                       # la radiation d'une chaîne ne dit rien de ce magasin


def test_fin_deduite_du_successeur_sinon_inconnue():
    a, b = _etab("111111111", "2010-01-01"), _etab("222222222", "2013-09-01")
    xa, xb = rec.chronologie([a, b], [], [])
    assert (xa.fin, xa.fin_source, xa.fin_estimee) == ("2013-09-01", rec.SOURCE_SUCCESSEUR, True)
    assert xb.fin_inconnue and xb.fin == "" and not xb.fin_estimee


def test_verification_terrain_exclut_ou_corrige():
    a, b = _etab("111111111", "2010-01-01"), _etab("222222222", "2013-09-01", actif=True)
    verifs = rec.lire_verifications({"verifications": [
        {"siret": "11111111100011", "statut": "corrige", "date_fin": "2012-12-31", "date_verification": "2026-12-01"},
        {"siret": "22222222200011", "statut": "exclu", "date_verification": "2026-12-01"},
        {"siret": "123", "statut": "exclu"},                         # SIRET invalide : ignoré
        {"siret": "33333333300011", "statut": "inconnu"},             # statut inconnu : ignoré
    ]})
    assert set(verifs) == {"11111111100011", "22222222200011"}
    [x] = rec.chronologie([a, b], [], [], verifs)
    assert (x.fin, x.fin_source, x.fin_estimee) == ("2012-12-31", rec.SOURCE_VERIFICATION, False)
    assert x.verification.date_verification == "2026-12-01"


# --- Vacance ----------------------------------------------------------------------------------------------
def test_vacance_entre_deux_exploitants_marquee_estimee_si_une_borne_l_est():
    a = _etab("111111111", "2010-01-01", "2014-12-31")
    b = _etab("222222222", "2015-07-01")
    c = _etab("333333333", "2018-01-01", actif=True)
    xs = rec.chronologie([a, b, c], [_cession("222222222", "999999999", "2017-06-30")], [])
    periodes = rec.vacances(xs, AUJOURDHUI)
    assert [(v.debut, v.fin, v.estimee) for v in periodes] == [
        ("2014-12-31", "2015-07-01", False), ("2017-06-30", "2018-01-01", True)]


def test_pas_de_vacance_calculee_apres_une_fin_inconnue_ni_pendant_un_chevauchement():
    a = _etab("111111111", "2010-01-01", nb=40)                       # fermé, fin inconnue, pas de successeur
    xs = rec.chronologie([a], [], [])
    assert rec.vacances(xs, AUJOURDHUI) == []
    b, c = _etab("222222222", "2010-01-01", "2016-01-01"), _etab("333333333", "2012-01-01", actif=True)
    assert rec.vacances(rec.chronologie([b, c], [], []), AUJOURDHUI) == []


# --- Ventes de fonds --------------------------------------------------------------------------------------
def test_insertion_provisoire_puis_definitive_une_seule_vente():
    v1 = _cession("111111111", "222222222", "2016-02-15", parution="2016-02-20", id_="A1")
    v2 = _cession("111111111", "222222222", "2016-02-15", parution="2016-03-10", id_="A2")
    assert [c.id for c in rec.dedoublonner_cessions([v1, v2])] == ["A2"]


def test_l_avis_rectificatif_remplace_l_annonce_d_origine():
    v1 = _cession("111111111", "222222222", "2016-02-15", prix=10_000, id_="A1")
    v2 = _cession("111111111", "222222222", "2016-02-14", prix=100_000, id_="A2", rectifie="A1")
    [c] = rec.dedoublonner_cessions([v1, v2])
    assert (c.id, c.prix) == ("A2", 100_000)


def test_cessions_rattachees_par_adresse_puis_par_siren_dans_la_meme_rue():
    xs = rec.chronologie([_etab("111111111", "2010-01-01"), _etab("222222222", "2016-03-01", actif=True)], [], [])
    a_l_adresse = _cession("111111111", "222222222", "2016-02-15", id_="A1")
    sans_numero = _cession("555555555", "111111111", "2009-12-01", cles=("|RUE DE LA LOGE",), id_="A2")
    autre_numero = _cession("777777777", "888888888", "2012-01-01", cles=("9|RUE DE LA LOGE",), id_="A3")
    autre_rue = _cession("222222222", "999999999", "2020-01-01", cles=("3|RUE FOCH",), id_="A4")
    resultat = rec.cessions_du_local(CLE, [a_l_adresse, autre_numero], [sans_numero, a_l_adresse, autre_rue], xs)
    assert [(c.cession.id, c.rattachement, c.acquereur_connu) for c in resultat] == [
        ("A2", "SIREN + rue", True), ("A1", "adresse", True)]


# --- Procédures -------------------------------------------------------------------------------------------
def test_les_avis_d_une_meme_affaire_forment_une_procedure():
    avis = [
        _avis("111111111", "Redressement judiciaire (ouverture)", "2019-03-04", "P1"),
        _avis("111111111", "Redressement judiciaire (ouverture)", "2019-03-04", "P1bis"),   # publié deux fois
        _avis("111111111", "État / liste des créances", "2019-09-01", "P2"),
        _avis("111111111", "Liquidation judiciaire (conversion)", "2020-01-15", "P3"),
        _avis("111111111", "Clôture pour insuffisance d'actif", "2022-06-01", "P4"),
    ]
    [p] = rec.regrouper_procedures(avis)
    assert p.debut == "2019-03-04" and len(p.etapes) == 4 and p.nb_avis == 5
    assert p.statut == "Liquidation clôturée (insuffisance d'actif)"


def test_une_nouvelle_ouverture_apres_cloture_est_une_seconde_procedure():
    avis = [_avis("1", "Sauvegarde", "2012-01-01", "a"), _avis("1", "Clôture (extinction du passif)", "2014-01-01", "b"),
            _avis("1", "Liquidation judiciaire (ouverture)", "2018-01-01", "c")]
    assert [p.debut for p in rec.regrouper_procedures(avis)] == ["2012-01-01", "2018-01-01"]


def test_procedure_retenue_seulement_pendant_ou_juste_apres_l_exploitation():
    x = rec.chronologie([_etab("111111111", "2015-01-01", "2018-12-31", nb=12, siege=False)], [], [])[0]
    avis = [_avis("111111111", "Redressement judiciaire (ouverture)", "2010-05-01", "avant"),
            _avis("111111111", "Clôture pour insuffisance d'actif", "2011-01-01", "avant2"),
            _avis("111111111", "Redressement judiciaire (ouverture)", "2019-06-01", "juste-apres")]
    [p] = rec.procedures_du_local(x, avis, AUJOURDHUI)
    assert p.debut == "2019-06-01" and p.multi_sites


# --- Comptes par exercice ---------------------------------------------------------------------------------
def test_statut_des_comptes_par_exercice():
    e = replace(_etab("111111111", "2021-06-01", actif=True), ca=250_000, resultat_net=8_000, annee_finances="2023")
    x = rec.chronologie([e], [], [])[0]
    depots = [DepotComptes("C1", "111111111", "2022-07-01", "2021-12-31", False, "Comptes annuels"),
              DepotComptes("C2", "111111111", "2023-07-01", "2022-12-31", True, "Comptes annuels")]
    lignes = {ex.annee: ex for ex in indicateurs.comptes_exploitant(x, depots, None, AUJOURDHUI)}
    assert lignes["2021"].statut == indicateurs.STATUT_PUBLIE
    assert lignes["2022"].statut == indicateurs.STATUT_CONFIDENTIEL
    assert (lignes["2023"].statut, lignes["2023"].chiffre_affaires) == (indicateurs.STATUT_PUBLIE, 250_000)
    assert lignes["2024"].statut == indicateurs.STATUT_ABSENT
    assert lignes["2025"].statut == indicateurs.STATUT_ABSENT          # clos depuis 11 mois : délai dépassé
    assert indicateurs.comptes_exploitant(x, depots, None, date(2026, 5, 1))[-1].statut == indicateurs.STATUT_ATTENTE


def test_pappers_complete_les_chiffres_et_la_confidentialite():
    x = rec.chronologie([_etab("111111111", "2022-01-01", "2023-12-31")], [], [])[0]
    pappers = ComptesPappers((ExercicePappers("2022", 300_000, 9_000, 3, False),
                              ExercicePappers("2023", None, None, None, True)))
    lignes = indicateurs.comptes_exploitant(x, [], pappers, AUJOURDHUI)
    assert [(e.annee, e.statut, e.chiffre_affaires) for e in lignes] == [
        ("2022", indicateurs.STATUT_PUBLIE, 300_000), ("2023", indicateurs.STATUT_CONFIDENTIEL, None)]


def test_entreprise_individuelle_sans_obligation_de_depot():
    x = rec.chronologie([_etab("111111111", "2023-01-01", "2024-12-31", nature="1000")], [], [])[0]
    assert {e.statut for e in indicateurs.comptes_exploitant(x, [], None, AUJOURDHUI)} == {indicateurs.STATUT_EI}


# --- Score de stabilité et dossier complet ----------------------------------------------------------------
def test_score_de_stabilite_bornes_et_repondération():
    assert indicateurs.score_stabilite({"duree": 10, "sinistralite": 0, "vacance": 0})[0] == 100
    assert indicateurs.score_stabilite({"duree": 0, "sinistralite": 1, "vacance": 0.25})[0] == 0
    score, composantes = indicateurs.score_stabilite({"duree": 5, "sinistralite": None, "vacance": None})
    assert (score, composantes) == (50, {"duree": 50})
    assert indicateurs.score_stabilite({"duree": None, "sinistralite": None, "vacance": None}) == (None, {})


def test_dossier_complet_d_un_local():
    a = _etab("111111111", "2010-01-01")
    b = _etab("222222222", "2016-03-01", actif=True)
    vente = _cession("111111111", "222222222", "2016-02-15", prix=180_000)
    annonces = {
        "111111111": AnnoncesSiren(
            procedures=(_avis("111111111", "Redressement judiciaire (ouverture)", "2015-04-01", "P1"),),
            depots=(), cessions=(vente,), radiations=()),
        "222222222": AnnoncesSiren((), (DepotComptes("C", "222222222", "2017-07-01", "2016-12-31", True, "Comptes"),),
                                   (), ()),
    }
    d = dossier.construire(CLE, [a, b], [vente], annonces, {}, {}, AUJOURDHUI)
    assert [x.etab.siren for x in d.exploitants] == ["111111111", "222222222"]
    assert len(d.cessions) == 1 and d.cessions[0].cession.prix == 180_000
    assert len(d.procedures) == 1
    assert d.vacances[0].jours == 15 and d.vacances[0].estimee
    assert d.richesse.nb_cessions_avec_prix == 1 and d.richesse.nb_exercices_confidentiels == 1
    assert d.indicateurs.nb_exploitants == 2 and d.indicateurs.duree_estimee
    assert 0 <= d.indicateurs.stabilite <= 100


def test_local_d_angle_cessions_publiees_sous_l_une_ou_l_autre_adresse():
    xs = rec.chronologie([_etab("111111111", "2010-01-01", actif=True)], [], [])
    sous_l_autre_rue = _cession("555555555", "111111111", "2009-12-01", cles=("1|RUE DE L'AIGUILLERIE",), id_="A1")
    [c] = rec.cessions_du_local((CLE, "1|RUE DE L'AIGUILLERIE"), [sous_l_autre_rue], [], xs)
    assert c.rattachement == "adresse"
    assert rec.cessions_du_local(CLE, [sous_l_autre_rue], [], xs) == []
