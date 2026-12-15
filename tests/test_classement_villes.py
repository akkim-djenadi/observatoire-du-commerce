from datetime import date

import pytest

import classement_villes as K
import prospection as P
from comparaison import Commune


def _ville(nom: str, code: str, population: int, defaillances: int) -> P.ChiffresProcedures:
    commune = Commune(nom, code, code[:2], population, ("00000",))
    actuel = {"liquidations": defaillances, "redressements": 0, "sauvegardes": 0, "conversions": 0, "clotures": 0}
    avant = {**actuel, "liquidations": max(defaillances - 1, 0)}
    return P.ChiffresProcedures(commune, date(2025, 12, 1), date(2026, 11, 30), actuel, avant)


LYON = _ville("Lyon", "69123", 100_000, 195)          # 19,5
GRENOBLE = _ville("Grenoble", "38185", 100_000, 177)  # 17,7
MONTPELLIER = _ville("Montpellier", "34172", 100_000, 141)
NICE = _ville("Nice", "06088", 100_000, 134)
RENNES = _ville("Rennes", "35238", 100_000, 71)


def test_trente_et_une_villes_par_defaut_avec_montpellier():
    assert len(K.VILLES_DEFAUT) == 31
    assert len(set(K.VILLES_DEFAUT.values())) == 31
    assert K.VILLES_DEFAUT["Montpellier"] == "34172"
    assert K.VILLES_DEFAUT["Ajaccio"] == "2A004"


def test_classe_du_pire_au_meilleur():
    tous = K.classer([RENNES, MONTPELLIER, LYON, NICE, GRENOBLE])
    assert [c.commune.nom for c in tous] == ["Lyon", "Grenoble", "Montpellier", "Nice", "Rennes"]


def test_ex_aequo_departages_par_le_taux_non_arrondi():
    bordeaux = _ville("Bordeaux", "33063", 268_000, 523)   # 19,51…
    lyon = _ville("Lyon", "69123", 519_127, 1014)          # 19,53…
    assert [c.commune.nom for c in K.classer([bordeaux, lyon])] == ["Lyon", "Bordeaux"]


def test_ville_sans_population_en_fin_de_classement():
    sans = _ville("Inconnue", "99999", 0, 10)
    assert K.classer([sans, RENNES])[-1] is sans


def test_mediane_hors_ville_de_reference():
    # Sans Montpellier : 19,5 · 17,7 · 13,4 · 7,1 → (17,7 + 13,4) / 2
    tous = K.classer([LYON, GRENOBLE, MONTPELLIER, NICE, RENNES])
    assert K.mediane_hors(tous, "34172") == pytest.approx(15.6)
    assert K.mediane_hors(tous, "") == 14.1
    assert K.mediane_hors([], "34172") is None


def test_tableau_rangs_et_colonnes():
    df = K.tableau(K.classer([NICE, LYON, MONTPELLIER]))
    assert list(df["Rang"]) == [1, 2, 3]
    assert list(df["Ville"]) == ["Lyon", "Montpellier", "Nice"]
    assert list(df[K.COL_TAUX]) == [19.5, 14.1, 13.4]
    assert {"Défaillances", "Liquidations", "Redressements", "Sauvegardes", "Habitants"} <= set(df.columns)


def test_rang_de_la_reference():
    tous = K.classer([NICE, LYON, MONTPELLIER])
    assert K.rang(tous, "34172") == 2
    assert K.rang(tous, "00000") is None


def test_legende_dit_la_periode_et_les_couleurs():
    texte = K.legende([LYON, MONTPELLIER], mediane=14.1, nb_autres=1, reference="Montpellier",
                      en_avant="Grenoble")
    assert "décembre 2025 à novembre 2026" in texte
    assert "En rouge : Grenoble" in texte and "en orange : Montpellier" in texte


def test_chiffres_mis_en_cache_par_mois(tmp_path, monkeypatch):
    appels = []

    def faux_chiffres(commune, aujourd_hui):
        appels.append(commune.nom)
        return LYON

    monkeypatch.setattr(K, "CACHE", tmp_path)
    monkeypatch.setattr(K.P, "chiffres", faux_chiffres)
    premier = K.chiffres_du_mois(LYON.commune, date(2026, 12, 15))
    second = K.chiffres_du_mois(LYON.commune, date(2026, 12, 20))
    assert appels == ["Lyon"]
    assert second.defaillances == premier.defaillances == 195


def test_couleurs_reference_orange_mise_en_avant_rouge():
    from ui_charts_classement import NEUTRE, ORANGE, ROUGE, couleurs_barres
    assert couleurs_barres(["Lyon", "Grenoble", "Montpellier"], "Montpellier", "Grenoble") == [NEUTRE, ROUGE, ORANGE]


def _page():
    import vue_classement
    vue_classement.page()


def test_page_classement_affichee(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(K, "charger", lambda codes, mois: K.classer([LYON, GRENOBLE, MONTPELLIER, NICE, RENNES]))
    at = AppTest.from_function(_page).run(timeout=30)
    assert not at.exception
    assert any("Médiane" in m.label for m in at.metric)
    assert "En rouge : Grenoble" in " ".join(c.value for c in at.caption)
