import json

import pytest

import pouvoir_achat as PA

MONTPELLIER = PA.Lieu("34172", "Montpellier", "34", 310_240, 3.8767, 43.6108)
LATTES = PA.Lieu("34129", "Lattes", "34", 17_351, 3.9037, 43.5675)
PEROLS = PA.Lieu("34198", "Pérols", "34", 9_400, 3.9530, 43.5640)
NIMES = PA.Lieu("30189", "Nîmes", "30", 151_839, 4.3601, 43.8367)
PARIS = PA.Lieu("75056", "Paris", "75", 2_100_000, 2.3522, 48.8566)
TOUTES = [MONTPELLIER, LATTES, PEROLS, NIMES, PARIS]


def test_distance_a_vol_d_oiseau():
    assert PA.distance_km(MONTPELLIER, NIMES) == pytest.approx(45, abs=1.5)
    assert PA.distance_km(MONTPELLIER, MONTPELLIER) == 0


def test_voisines_dans_le_rayon_sans_la_ville():
    proches = PA.voisines(MONTPELLIER, TOUTES, 50)
    assert {v.code for v in proches} == {"34129", "34198", "30189"}
    assert {v.code for v in PA.voisines(MONTPELLIER, TOUTES, 20)} == {"34129", "34198"}


def test_lecture_melodi_garde_les_communes_et_le_millesime():
    reponse = {"observations": [
        {"dimensions": {"GEO": "2026-COM-34129", "TIME_PERIOD": "2023"}, "measures": {"OBS_VALUE_NIVEAU": {"value": 29720.0}}},
        {"dimensions": {"GEO": "2026-COM-34999", "TIME_PERIOD": "2023"}, "measures": {"OBS_VALUE_NIVEAU": {}}},
    ]}
    assert PA.lire_melodi(reponse) == ({"34129": 29720.0}, "2023")


def test_revenus_interroges_par_paquets_et_mis_en_cache(tmp_path, monkeypatch):
    appels = []

    def faux_melodi(codes):
        appels.append(list(codes))
        return {c: 20000.0 + i for i, c in enumerate(codes)}, "2023"

    monkeypatch.setattr(PA, "CACHE", tmp_path)
    monkeypatch.setattr(PA, "PAQUET", 2)
    monkeypatch.setattr(PA, "_interroger_melodi", faux_melodi)
    codes = ["34129", "34172", "34198"]
    revenus, annee = PA.revenus_medians(codes)
    assert annee == "2023" and set(revenus) == set(codes)
    assert [len(a) for a in appels] == [2, 1]
    PA.revenus_medians(codes)                      # tout est en cache : aucune nouvelle requête
    assert len(appels) == 2
    assert json.loads((tmp_path / "filosofi_med_sl.json").read_text())["annee"] == "2023"


def _diag(rayon=50, top=10):
    revenus = {"34172": 21440.0, "34129": 29720.0, "34198": 27500.0, "30189": 19780.0}
    return PA.diagnostiquer(MONTPELLIER, TOUTES, revenus, "2023", rayon_km=rayon, top=top)


def test_top_des_communes_les_plus_aisees():
    d = _diag()
    assert [c.lieu.nom for c in d.top] == ["Lattes", "Pérols", "Nîmes"]
    assert d.top[0].distance_km == pytest.approx(5.1, abs=0.5)
    assert d.top[0].ecart_pct == pytest.approx(38.6, abs=0.1)      # 29 720 / 21 440 - 1


def test_position_de_la_ville_parmi_les_communes_du_rayon():
    d = _diag()
    assert d.revenu_ville == 21440.0
    assert (d.rang, d.nb_classees) == (3, 4)                        # Lattes, Pérols, Montpellier, Nîmes
    assert d.habitants_plus_aises == 17_351 + 9_400
    assert d.communes_plus_aisees == 2


def test_top_limite_et_communes_sans_donnee_comptees():
    d = _diag(top=1)
    assert len(d.top) == 1
    revenus = {"34172": 21440.0, "34129": 29720.0}
    d2 = PA.diagnostiquer(MONTPELLIER, TOUTES, revenus, "2023", rayon_km=50)
    assert d2.sans_donnee == 2                                     # Pérols et Nîmes non diffusées


def test_ville_sans_revenu_publie():
    d = PA.diagnostiquer(MONTPELLIER, TOUTES, {"34129": 29720.0}, "2023", rayon_km=50)
    assert d.revenu_ville is None and d.rang is None
    assert [c.ecart_pct for c in d.top] == [None]


def test_argumentaire_chiffre():
    texte = _diag().argumentaire()
    assert "Montpellier" in texte and "50 km" in texte
    assert "26 751 habitants" in texte                              # 17 351 + 9 400
    assert "Lattes" in texte


def test_taille_minimale_des_communes():
    revenus = {"34172": 21440.0, "34129": 29720.0, "34198": 27500.0, "30189": 19780.0}
    d = PA.diagnostiquer(MONTPELLIER, TOUTES, revenus, "2023", rayon_km=50, population_min=10_000)
    assert [c.lieu.nom for c in d.top] == ["Lattes", "Nîmes"]          # Pérols (9 400 hab.) écartée
    assert (d.rang, d.nb_classees, d.habitants_plus_aises) == (2, 3, 17_351)
    assert "de plus de 10 000 habitants" in d.argumentaire()


def test_graphique_top_puis_ville_en_orange():
    from ui_charts_pouvoir_achat import ORANGE, OCRE, lignes_graphique
    lignes = lignes_graphique(_diag())
    assert [e for e, _, _ in lignes] == ["Lattes · 5 km", "Pérols · 8 km", "Nîmes · 46 km", "Montpellier (3ᵉ)"]
    assert [c for _, _, c in lignes] == [OCRE, OCRE, OCRE, ORANGE]


def _page():
    import vue_pouvoir_achat
    vue_pouvoir_achat.page()


def test_page_pouvoir_achat_affichee(monkeypatch):
    from streamlit.testing.v1 import AppTest

    import vue_pouvoir_achat
    from comparaison import Commune
    monkeypatch.setattr(vue_pouvoir_achat, "choisir_commune",
                        lambda **_: ("Montpellier", Commune("Montpellier", "34172", "34", 310_240, ("34000",))))
    monkeypatch.setattr(PA, "analyser", lambda code, rayon, top, pop: _diag(rayon=rayon))
    at = AppTest.from_function(_page).run(timeout=30)
    assert not at.exception
    assert any(m.value == "3ᵉ sur 4" for m in at.metric)
    assert "26 751 habitants" in " ".join(m.value for m in at.markdown)
