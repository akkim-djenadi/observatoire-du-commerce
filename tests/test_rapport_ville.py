from datetime import date

import pandas as pd

import rapport_ville as RV
import tableau_ville as TV
from comparaison import Commune


def _chiffres(commune: Commune) -> TV.ChiffresVille:
    mois = pd.period_range("2022-01", "2026-11", freq="M").to_timestamp()
    large = pd.DataFrame({"mois": mois, "ouverture": 2, "creation": 30, "radiation": 5})
    return TV.chiffres(commune, large, date(2026, 11, 30))


def test_rapport_ville_complet_et_echappe():
    ch = _chiffres(Commune("Saint-<Test>", "1", "34", 12000, ()))
    h = RV.construire_html(ch, date(2026, 12, 1))
    assert "Saint-&lt;Test&gt; : les entreprises en chiffres" in h and "<Test>" not in h
    assert "de\n12/2025 à 11/2026" in h and "édité le 01/12/2026" in h
    assert "+0,0 % sur un an" in h and "15,0" in h          # dynamisme : 360 créations / 24 défaillances
    assert h.count("<tr>") == 1 + 5                          # en-tête + 2022 à 2026
    assert "2026 *" in h
    assert RV.nom_fichier(ch) == "tableau_de_bord_saint-test_2026-11"


def test_rapport_ville_sans_population():
    h = RV.construire_html(_chiffres(Commune("Ilot", "1", "2A", 0, ())), date(2026, 12, 1))
    assert "habitants" not in h.split("<div class=\"tuiles\">")[0]


def test_slug():
    from rapport_difficultes import slug
    assert slug("Saint-Étienne-d’Albagnan") == "saint-etienne-d-albagnan"
    assert slug("<>") == "ville"
