"""Lecture des réponses BAN, Recherche d'entreprises, BODACC et Pappers (module Histoire du Commerce)."""
import json

import pytest

from services import ban_client, bodacc_client, cle_local, pappers_client, sirene_client

# Annonce réelle du BODACC A (8 décembre 2026), abrégée : un fonds d'angle publié sous ses deux adresses
VENTE_ANGLE = {
    "id": "A20260235831", "dateparution": "2026-12-08", "familleavis": "vente",
    "url_complete": "https://www.bodacc.fr/annonce/detail-annonce/A/20260235/831",
    "listepersonnes": json.dumps({"personne": {"typePersonne": "pm", "denomination": "GRAND SLAM BURGER",
                                               "numeroImmatriculation": {"numeroIdentification": "797 903 127"}}}),
    "listeetablissements": json.dumps({"etablissement": {
        "origineFonds": "établissement principal acquis par achat au prix stipulé de 420000.00 euros",
        "activite": "restauration rapide à la française.",
        "adresse": {"numeroVoie": "1", "typeVoie": "Rue", "nomVoie": "de l'Aiguillerie et 7 Rue de La Loge,",
                    "codePostal": "34000", "ville": "Montpellier"}}}),
    "acte": json.dumps({"descriptif": "Cession sous acte authentique en date du 30/11/2026 Adresse de l'ancien "
                                      "propriétaire: 38t Rue de Rennes 35510 Cesson-Sévigné",
                        "dateCommencementActivite": "2026-11-30",
                        "vente": {"categorieVente": "Achat d'un fonds par une personne morale"}}),
    "listeprecedentproprietaire": json.dumps({"personne": {
        "typePersonne": "pm", "denomination": "LA BRIOCHE DOREE",
        "numeroImmatriculation": {"numeroIdentification": "318 906 591"}}}),
}


# --- Clé du local -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("adresse, attendu", [
    ("11 B RUE DE LA LOGE 34000 MONTPELLIER", "11B|RUE DE LA LOGE"),      # Sirene
    ("11bis Rue de la Loge", "11B|RUE DE LA LOGE"),                        # BAN
    ("11 Bis Rue de la Loge 34000 Montpellier", "11B|RUE DE LA LOGE"),     # BODACC
    ("11 RUE DE LA LOGE", "11|RUE DE LA LOGE"),                            # le 11 n'est pas le 11 bis
    ("BAT A 7 RUE DE LA LOGE 34000 MONTPELLIER", "7|RUE DE LA LOGE"),     # complément avant le numéro
    ("1 RUE DU PILA SAINT GELY 71 RUE DE L'AIGUILLERIE 34000 MONTPELLIER", "71|RUE DE L'AIGUILLERIE"),
    ("7 BOULEVARD DU JEU DE PAUME", "7|BOULEVARD DU JEU DE PAUME"),        # le B de BOULEVARD n'est pas un bis
])
def test_cle_identique_d_une_source_a_l_autre(adresse, attendu):
    assert cle_local.cle_texte(adresse) == attendu


def test_adresse_sans_numero_n_a_que_la_rue():
    assert cle_local.numero_de_cle(cle_local.cle_texte("Rue de la Loge 34000 Montpellier")) == ""


def test_un_fonds_d_angle_a_deux_cles():
    cles = cle_local.cles_multiples("1 Rue de l'Aiguillerie et 7 Rue de La Loge, 34000 Montpellier")
    assert cles == ["1|RUE DE L'AIGUILLERIE", "7|RUE DE LA LOGE"]


# --- BODACC -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("texte, attendu", [
    ("acquis par achat au prix stipulé de 420000.00 euros", 420000.0),
    ("au prix de 1 250 000,00 EUR", 1_250_000.0),
    ("moyennant le prix de 1.250.000 €", 1_250_000.0),
    ("fonds créé", None),
    ("au prix de 0 euros", None),
])
def test_prix_du_fonds(texte, attendu):
    assert bodacc_client.montant(texte) == attendu


def test_date_d_effet_acte_puis_jouissance_puis_parution():
    assert bodacc_client.date_acte("Acte en date du 13/03/2026 enregistré", "2026-04-01", "2026-04-17") == (
        "2026-03-13", True)
    assert bodacc_client.date_acte("", "2026-04-01", "2026-04-17") == ("2026-04-01", True)
    assert bodacc_client.date_acte("", "", "2026-04-17") == ("2026-04-17", False)


def test_lecture_d_une_vente_reelle():
    [c] = bodacc_client.lire_cession(VENTE_ANGLE)
    assert (c.prix, c.date_effet, c.date_effet_publiee) == (420000.0, "2026-11-30", True)
    assert (c.acquereur, c.siren_acquereur) == ("GRAND SLAM BURGER", "797903127")
    assert (c.cedant, c.siren_cedant) == ("LA BRIOCHE DOREE", "318906591")
    assert "7|RUE DE LA LOGE" in c.cles and "1|RUE DE L'AIGUILLERIE" in c.cles


def test_vente_a_plusieurs_cedants_publies_en_tableau():
    # Forme réelle (annonce A20200052427, rue de la Loge) : listeprecedentproprietaire est un tableau
    raw = {**VENTE_ANGLE, "listeprecedentproprietaire": json.dumps([
        {"personne": {"nom": "RUBIO", "prenom": "Thomas", "typePersonne": "pp",
                      "numeroImmatriculation": {"numeroIdentification": "321 788 119"}}},
        {"personne": {"denomination": "CRL", "numeroImmatriculation": {"numeroIdentification": "499 791 473"}}}]),
        "listeetablissements": json.dumps([json.loads(VENTE_ANGLE["listeetablissements"])])}
    [c] = bodacc_client.lire_cession(raw)
    assert (c.cedant, c.siren_cedant) == ("RUBIO Thomas et CRL", "321788119")
    assert c.prix == 420000.0


def test_vente_sans_etablissement_gardee_pour_le_rattachement_par_siren():
    [c] = bodacc_client.lire_cession({**VENTE_ANGLE, "listeetablissements": None})
    assert (c.cles, c.prix, c.siren_acquereur) == ((), None, "797903127")


def test_avis_rectificatif_designe_l_annonce_remplacee():
    raw = {"parutionavisprecedent": json.dumps({"nomPublication": "BODACC A", "numeroParution": "20140251",
                                                "numeroAnnonce": "1969"})}
    assert bodacc_client.id_rectifie(raw) == "A201402511969"
    assert bodacc_client.id_rectifie({}) == ""


def test_depot_de_comptes_confidentiel_ou_public():
    confidentiel = {"id": "C1", "dateparution": "2025-08-24", "depot": json.dumps({
        "dateCloture": "2024-12-31", "typeDepot": "Comptes annuels et rapports",
        "descriptif": "Les comptes annuels sont accompagnés d'une déclaration de confidentialité en application "
                      "du premier ou deuxième alinéa de l'article L. 232-25."})}
    public = {"id": "C2", "dateparution": "2015-09-24", "depot": json.dumps({
        "dateCloture": "2014-12-31", "typeDepot": "Comptes annuels et rapports"})}
    d1, d2 = bodacc_client.lire_depot(confidentiel, "797903127"), bodacc_client.lire_depot(public, "797903127")
    assert (d1.exercice, d1.confidentiel) == ("2024", True)
    assert (d2.exercice, d2.confidentiel) == ("2014", False)


def test_tri_des_annonces_par_famille():
    brutes = [VENTE_ANGLE, {"familleavis": "radiation", "dateparution": "2027-01-10"},
              {"familleavis": "collective", "id": "A1", "dateparution": "2020-05-02",
               "registre": ["797903127"],
               "jugement": json.dumps({"date": "2020-04-28",
                                       "nature": "Jugement d'ouverture d'une procédure de redressement judiciaire"})}]
    a = bodacc_client.trier_annonces("797903127", brutes)
    assert len(a.cessions) == 1 and len(a.radiations) == 1
    assert a.procedures[0].type == "Redressement judiciaire (ouverture)"
    assert a.procedures[0].date_jugement == "2020-04-28"


# --- Recherche d'entreprises ------------------------------------------------------------------------------
def _entreprise(siren, adresse, etat="A"):
    return {"siren": siren, "nom_complet": f"SOC {siren}", "nombre_etablissements": 1, "nature_juridique": "5710",
            "finances": {"2023": {"ca": 100, "resultat_net": 5}, "2024": {"ca": 120, "resultat_net": 7}},
            "dirigeants": [{"nom": "MARTIN", "prenoms": "Léa", "qualite": "Gérant"}],
            "matching_etablissements": [{"siret": f"{siren}00011", "adresse": adresse, "etat_administratif": etat,
                                         "date_creation": "2015-03-01", "liste_enseignes": ["LE COMPTOIR"],
                                         "activite_principale": "56.30Z", "est_siege": True}]}


def test_seuls_les_etablissements_au_numero_exact_sont_gardes():
    reponse = {"results": [_entreprise("111111111", "7 RUE DE LA LOGE 34000 MONTPELLIER"),
                           _entreprise("222222222", "364 RUE LOUIS LEPINE 34000 MONTPELLIER"),
                           _entreprise("333333333", "7 B RUE DE LA LOGE 34000 MONTPELLIER", etat="F")]}
    etabs = sirene_client.a_l_adresse(sirene_client.lire_page(reponse), {"7|RUE DE LA LOGE"})
    assert [e.siren for e in etabs] == ["111111111"]
    e = etabs[0]
    assert (e.enseigne, e.libelle, e.ca, e.annee_finances) == ("LE COMPTOIR", "LE COMPTOIR (SOC 111111111)", 120,
                                                               "2024")
    assert e.dirigeants == ("Léa MARTIN (Gérant)",)


def test_recherche_par_siren_retombe_sur_le_siege():
    entreprise = {"siren": "797903127", "nom_complet": "GRAND SLAM BURGER", "matching_etablissements": [],
                  "siege": {"siret": "79790312700018", "adresse": "16 RUE BOUSSAIROLLES 34000 MONTPELLIER",
                            "etat_administratif": "A"}}
    [e] = sirene_client.lire_page({"results": [entreprise]})
    assert (e.siret, e.nic, e.cle) == ("79790312700018", "00018", "16|RUE BOUSSAIROLLES")


# --- BAN --------------------------------------------------------------------------------------------------
def test_lecture_d_une_adresse_ban():
    feature = {"geometry": {"coordinates": [3.877209, 43.610203]}, "properties": {
        "label": "7 Rue de la Loge 34000 Montpellier", "score": 0.97, "id": "34172_3300_00007",
        "citycode": "34172", "postcode": "34000", "city": "Montpellier", "type": "housenumber",
        "housenumber": "7", "street": "Rue de la Loge"}}
    a = ban_client.lire_feature(feature)
    assert (a.voie, a.id_voie, a.est_numerotee) == ("RUE DE LA LOGE", "34172_3300", True)


def test_local_d_angle_une_suggestion_par_rue_proche():
    reponse = {"features": [
        {"properties": {"label": "5 Rue de la Loge", "street": "Rue de la Loge", "distance": 6}},       # même rue
        {"properties": {"label": "1 Rue de l'Aiguillerie", "street": "Rue de l'Aiguillerie", "distance": 11}},
        {"properties": {"label": "3 Rue de l'Aiguillerie", "street": "Rue de l'Aiguillerie", "distance": 19}},
        {"properties": {"label": "28 Rue Foch", "street": "Rue Foch", "distance": 38}},                # trop loin
    ]}
    voisins = ban_client.lire_voisins(reponse, "Rue de la Loge")
    assert [(v.libelle, v.distance_m) for v in voisins] == [("1 Rue de l'Aiguillerie", 11)]


# --- Pappers (facultatif) ---------------------------------------------------------------------------------
def test_pappers_distingue_comptes_confidentiels_et_publics():
    reponse = {"finances": [{"annee": 2022, "chiffre_affaires": 410000, "resultat": 12000, "effectif": 4},
                            {"annee": 2023, "chiffre_affaires": None, "resultat": None}],
               "comptes": [{"annee_cloture": 2023, "confidentialite": "Comptes confidentiels"},
                           {"annee_cloture": 2022, "confidentialite": "Public"},
                           {"date_cloture": "2021-12-31"}]}
    ex = {e.annee: e for e in pappers_client.lire_entreprise(reponse).exercices}
    assert (ex["2022"].chiffre_affaires, ex["2022"].effectif, ex["2022"].confidentiel) == (410000, 4, False)
    assert ex["2023"].confidentiel is True
    assert ex["2021"].confidentiel is None


def test_sans_cle_pappers_aucun_appel(monkeypatch):
    monkeypatch.delenv("PAPPERS_API_KEY", raising=False)
    assert pappers_client.cle_api({}) == ""
    assert pappers_client.cle_api({"PAPPERS_API_KEY": " abc "}) == "abc"
    monkeypatch.setenv("PAPPERS_API_KEY", "env")
    assert pappers_client.cle_api({}) == "env"
    monkeypatch.setattr(pappers_client, "get_json", lambda *a, **k: pytest.fail("Pappers appelé sans clé"))
    assert pappers_client.comptes("797903127", "") == pappers_client.ComptesPappers(())
