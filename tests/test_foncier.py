import io

import pandas as pd
import pytest

import foncier as F
import foncier_donnees as FD


def _pm(numero, voie, siren, forme="SAS", libelle="Société par actions simplifiée", groupe="personnes morales non remarquables",
        denomination=None, droit="Propriétaire", section="HM", nature="RUE"):
    return {"numero_voirie": numero, "indice_de_repetition": None, "nature_voie": nature, "nom_voie": voie,
            "numero_siren": siren, "denomination": denomination or f"SOC {siren}", "forme_juridique_abregee": forme,
            "forme_juridique_libelle": libelle, "groupe_personne_libelle": groupe, "code_droit_libelle": droit,
            "section": section, "numero_parcelle": 1, "niveau": 0}


def _commerce(numero, voie, zone="Écusson (cœur historique)", lat=43.61, lon=3.877):
    return {"numero": numero, "voie": voie, "zone": zone, "latitude": lat, "longitude": lon}


# --- Adresses -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("voie,avec_type,attendu", [
    ("RUE DU FAUBOURG DU COURREAU", True, "FAUBOURG DU COURREAU"),
    ("DU FAUBOURG DU COURREAU", False, "FAUBOURG DU COURREAU"),
    ("BOULEVARD DU JEU DE PAUME", True, "JEU DE PAUME"),
    ("FBG DE NIMES", False, "FAUBOURG DE NIMES"),
    ("RUE DE L'ARGENTERIE", True, "ARGENTERIE"),
    ("PLACE SAINT-DENIS", True, "SAINT DENIS"),
    ("AV ST LAZARE", True, "SAINT LAZARE"),
])
def test_normaliser_voie(voie, avec_type, attendu):
    assert F.normaliser_voie(voie, retirer_type=avec_type) == attendu


def test_numero():
    assert F.numero("0007") == 7 and F.numero("12 bis") == 12 and F.numero(None) is None and F.numero("") is None


# --- Construction des locaux commerciaux -----------------------------------------------------------------------

def test_construire_locaux_apparie_et_presume_les_particuliers():
    commerces = pd.DataFrame([_commerce("7", "RUE DE L'ARGENTERIE"), _commerce("7", "RUE DE L'ARGENTERIE"),
                              _commerce("12", "BOULEVARD DU JEU DE PAUME", zone="Faubourgs du centre"),
                              _commerce("3", "RUE EN GONDEAU")])
    pm = pd.DataFrame([
        _pm("0007", "DE L ARGENTERIE", "111"), _pm("0007", "DE L ARGENTERIE", "111"),      # 2 lots, 1 propriétaire
        _pm("0007", "DE L ARGENTERIE", "999", droit="Syndic de copropriété"),               # pas un propriétaire
        _pm("0012", "DU JEU DE PAUME", "222", forme="SCI", nature="BD", section="HN"),
    ])
    loc = F.construire_locaux(commerces, pm, sections=[])
    assert len(loc) == 3                                                                    # 3 adresses, 1 local chacune
    par_adresse = loc.set_index("adresse")
    assert par_adresse.loc["7 ARGENTERIE", "proprietaire"] == "111"
    assert par_adresse.loc["12 JEU DE PAUME", "section"] == "HN"
    gondeau = par_adresse.loc["3 EN GONDEAU"]
    assert gondeau["particulier"] and gondeau["proprietaire"] == "particulier:3 EN GONDEAU"
    assert par_adresse.loc["7 ARGENTERIE", "nb_commerces"] == 2


def test_section_retrouvee_par_les_coordonnees():
    carre = {"type": "FeatureCollection", "features": [{"properties": {"code": "HO"}, "geometry": {
        "type": "Polygon", "coordinates": [[[3.0, 43.0], [4.0, 43.0], [4.0, 44.0], [3.0, 44.0], [3.0, 43.0]]]}}]}
    sections = FD.sections_depuis_geojson(carre)
    assert FD.section_du_point(43.5, 3.5, sections) == "HO"
    assert FD.section_du_point(45.0, 3.5, sections) is None
    loc = F.construire_locaux(pd.DataFrame([_commerce("3", "RUE EN GONDEAU", lat=43.5, lon=3.5)]), pd.DataFrame(
        columns=list(_pm("1", "X", "1"))), sections=sections)
    assert loc.iloc[0]["section"] == "HO"


# --- Diagnostic ---------------------------------------------------------------------------------------------------

def _locaux(lignes):
    base = {"adresse": "", "zone": "", "section": "", "denomination": "", "forme": "", "forme_libelle": "", "groupe": "",
            "particulier": False, "nb_commerces": 1}
    return pd.DataFrame([{**base, **l} for l in lignes])


LOCAUX = _locaux(
    [{"proprietaire": f"particulier:{i}", "particulier": True, "denomination": "Particulier présumé"} for i in range(4)]
    + [{"proprietaire": "SCI1", "forme": "SCI", "denomination": "SCI DU PARC"}] * 2
    + [{"proprietaire": "SCI2", "forme": "SCI", "denomination": "SCI GRANDE"}] * 5
    + [{"proprietaire": "SAS1", "forme": "SAS", "denomination": "FONCIERE SUD"}]
    + [{"proprietaire": "HLM", "forme": "EPIC", "groupe": "office HLM", "denomination": "ACM HABITAT"}] * 2
    + [{"proprietaire": "ASSO", "forme": "ASS", "denomination": "ASSOCIATION X"}]
)


def test_categories():
    d = F.generer_diagnostic_foncier(LOCAUX, seuil=3)
    cat = d.locaux.groupby("proprietaire")["categorie"].first()
    assert cat["particulier:0"] == F.PETITS and cat["SCI1"] == F.PETITS
    assert cat["SCI2"] == F.FONCIERES               # SCI avec 5 locaux > seuil : multi-détenteur
    assert cat["SAS1"] == F.FONCIERES and cat["HLM"] == F.PUBLICS and cat["ASSO"] == F.AUTRES


def test_synthese_et_ratios():
    d = F.generer_diagnostic_foncier(LOCAUX, seuil=3)
    s = d.synthese.set_index("Catégorie")
    assert (s.loc[F.PETITS, "Nb propriétaires"], s.loc[F.PETITS, "Nb locaux"]) == (5, 6)
    assert (s.loc[F.FONCIERES, "Nb propriétaires"], s.loc[F.FONCIERES, "Nb locaux"]) == (2, 6)
    assert s.loc[F.PUBLICS, "Nb locaux"] == 2 and s.loc[F.AUTRES, "Nb locaux"] == 1
    assert s["Nb locaux"].sum() == len(LOCAUX) == 15
    assert s.loc[F.PETITS, "% du parc commercial"] == 40.0
    assert s.loc[F.PETITS, "% des propriétaires"] == 55.6          # 5 sur 9 propriétaires
    assert d.taux_independance == 40.0
    assert d.concentration_top10 == 73.3                            # 11 locaux des personnes morales identifiées / 15
    assert d.concentration_top5 == 73.3
    assert list(d.top.columns)[:3] == ["Rang", "Propriétaire", "Catégorie"]
    assert d.top.iloc[0]["Propriétaire"] == "SCI GRANDE" and d.top.iloc[0]["Nb locaux"] == 5


def test_distribution_par_tranche():
    d = F.generer_diagnostic_foncier(LOCAUX, seuil=3).distribution.set_index("Tranche")
    assert d.loc["1 local", "Particuliers présumés"] == 4
    assert d.loc["1 local", "Personnes morales"] == 2              # SAS1, ASSO
    assert d.loc["2 à 3 locaux", "Personnes morales"] == 2         # SCI1, HLM
    assert d.loc["4 à 10 locaux", "Personnes morales"] == 1
    assert d.loc["Plus de 10 locaux", "Personnes morales"] == 0


def test_seuil_parametrable():
    d = F.generer_diagnostic_foncier(LOCAUX, seuil=5)
    assert d.locaux.groupby("proprietaire")["categorie"].first()["SCI2"] == F.PETITS


def test_perimetre_vide():
    d = F.generer_diagnostic_foncier(LOCAUX.iloc[0:0], seuil=3)
    assert d.taux_independance is None and d.synthese["Nb locaux"].sum() == 0


def test_exports():
    d = F.generer_diagnostic_foncier(LOCAUX, seuil=3, perimetre="Écusson")
    md = d.vers_markdown()
    assert md.startswith("# Diagnostic du foncier commercial · Écusson")
    assert "| Petits propriétaires (particuliers + SCI ≤ 3 locaux) | 5 | 55,6 % | 6 | 40,0 % |" in md
    assert "Taux d'indépendance commerciale : **40,0 %**" in md
    csv = pd.read_csv(io.BytesIO(d.vers_csv()), sep=";")
    assert list(csv.columns)[:2] == ["Catégorie", "Nb propriétaires"]


def test_reseaux_exclus_et_amenageur_public():
    commerces = pd.DataFrame([_commerce("1", "RUE A"), _commerce("2", "RUE B")])
    pm = pd.DataFrame([
        _pm("1", "A", "444608442", forme="SA", libelle="SA à directoire (s.a.i.)", denomination="ENEDIS"),
        _pm("2", "B", "AMEN", forme="SA", libelle="SA à conseil d’administration (s.a.i.)",
            denomination="SOCIETE D'AMENAGEMENT DE MONTPELLIER MEDITERRANEE METROPOLE"),
    ])
    loc = F.construire_locaux(commerces, pm, sections=[])
    assert loc.set_index("adresse").loc["1 A", "particulier"]          # poste ENEDIS retiré : particulier présumé
    d = F.generer_diagnostic_foncier(loc)
    assert d.locaux.set_index("adresse").loc["2 B", "categorie"] == F.PUBLICS


# --- Ville quelconque et rues ---------------------------------------------------------------------------------

def test_colonne_rue_pour_choisir_les_rues():
    commerces = pd.DataFrame([_commerce("7", "RUE DE L'ARGENTERIE"), _commerce("12", "BOULEVARD DU JEU DE PAUME")])
    loc = F.construire_locaux(commerces, pd.DataFrame(columns=list(_pm("1", "X", "1"))), sections=[])
    assert sorted(loc["rue"]) == ["BOULEVARD DU JEU DE PAUME", "RUE DE L'ARGENTERIE"]
    assert F.rues_par_importance(loc) == [("BOULEVARD DU JEU DE PAUME", 1), ("RUE DE L'ARGENTERIE", 1)]


def test_commerces_d_une_ville_sans_domiciliations():
    from etablissements import Etablissement
    def e(siret, siren, numero, voie, actif=True, adresse=""):
        return Etablissement(siret, siren, "N", "", "47.11B", adresse or f"{numero} {voie}", numero, voie, 43.4, 3.7,
                             "2020-01-01", "", actif, True)
    domicile = [e(f"D{i}", f"S{i}", "5", "RUE DES AFFAIRES") for i in range(6)]        # 6 entreprises : domiciliation
    stock = domicile + [e("A", "1", "3", "QUAI DE BOSC"), e("B", "2", "8", "GRAND RUE MARIO ROUSTAN"),
                        e("C", "3", "9", "QUAI DE BOSC", actif=False), e("E", "4", "2", "RUE X", adresse="2 RUE X chez MBE")]
    df = FD.commerces_actifs(stock)
    assert list(df["voie"]) == ["QUAI DE BOSC", "GRAND RUE MARIO ROUSTAN"]  # inactif et domiciliations écartés
    assert list(df.columns) == ["numero", "voie", "latitude", "longitude", "zone"]


def test_preparer_une_ville(monkeypatch, tmp_path):
    from etablissements import Etablissement
    monkeypatch.setattr(FD, "DOSSIER", tmp_path)
    monkeypatch.setattr(FD.etablissements, "collecter", lambda commune, nafs, depuis: [
        Etablissement("A", "1", "N", "", "47.11B", "3 QUAI DE BOSC", "3", "QUAI DE BOSC", 43.4, 3.7, "", "", True, True)])
    monkeypatch.setattr(FD, "extraire_locaux", lambda code: pd.DataFrame([_pm("3", "DE BOSC", "777", nature="QU")]))
    monkeypatch.setattr(FD, "telecharger_sections", lambda code: {"type": "FeatureCollection", "features": []})
    assert not FD.ville_prete("34301")
    FD.preparer_ville("34301")
    assert FD.ville_prete("34301")
    loc = F.locaux_de_la_ville("34301")
    assert list(loc["proprietaire"]) == ["777"] and list(loc["rue"]) == ["QUAI DE BOSC"]


@pytest.mark.parametrize("rue,attendu", [
    ("RUE DE L'AIGUILLERIE", "Rue de l'Aiguillerie"),
    ("GRAND RUE MARIO ROUSTAN", "Grand Rue Mario Roustan"),
    ("PLACE SAINT-DENIS", "Place Saint-Denis"),
    ("QUAI DE LA REPUBLIQUE", "Quai de la Republique"),
])
def test_joli_nom_de_rue(rue, attendu):
    assert F.joli_nom_de_rue(rue) == attendu
