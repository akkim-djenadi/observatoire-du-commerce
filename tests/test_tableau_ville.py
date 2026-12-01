from datetime import date

import pandas as pd

import tableau_ville as V
from comparaison import Commune

BEZIERS = Commune("Béziers", "34032", "34", 80_000, ("34500",))


def _large(debut: str, fin: str, ouverture, creation, radiation=5) -> pd.DataFrame:
    mois = pd.period_range(debut, fin, freq="M").to_timestamp()
    o = ouverture if callable(ouverture) else (lambda m: ouverture)
    c = creation if callable(creation) else (lambda m: creation)
    return pd.DataFrame({"ville": "Béziers", "mois": mois, "ouverture": [o(m) for m in mois],
                         "creation": [c(m) for m in mois], "radiation": radiation})


def test_periode_mois_complets_sur_cinq_ans():
    assert V.periode(date(2026, 12, 1)) == (date(2022, 1, 1), date(2026, 11, 30))
    assert V.periode(date(2027, 1, 15)) == (date(2022, 1, 1), date(2026, 12, 31))


def test_douze_derniers_mois_contre_douze_precedents():
    # 2 défaillances par mois jusqu'en novembre 2025, puis 3 ; 30 créations par mois
    large = _large("2022-01", "2026-11", lambda m: 3 if m >= pd.Timestamp("2025-12-01") else 2, 30)
    ch = V.chiffres(BEZIERS, large, date(2026, 11, 30))
    assert (ch.debut, ch.fin) == (date(2025, 12, 1), date(2026, 11, 30))
    assert (ch.defaillances, ch.defaillances_avant, ch.evolution_defaillances) == (36, 24, 50.0)
    assert (ch.creations, ch.evolution_creations, ch.radiations) == (360, 0.0, 60)
    assert ch.defaillances_10000 == 4.5 and ch.dynamisme == 10.0
    assert [a.libelle for a in ch.annees] == ["2022", "2023", "2024", "2025", "2026 *"]
    assert ch.annees[-1].defaillances == 33          # 11 mois à 3


def test_sans_population_ni_defaillance():
    large = _large("2025-01", "2026-11", 0, 4)
    ch = V.chiffres(Commune("X", "1", "2A", 0, ()), large, date(2026, 11, 30))
    assert ch.defaillances_10000 is None and ch.dynamisme is None and ch.evolution_defaillances is None


def test_phrases_et_evolution():
    large = _large("2022-01", "2026-11", lambda m: 3 if m >= pd.Timestamp("2025-12-01") else 2, 30)
    p = V.phrases(V.chiffres(BEZIERS, large, date(2026, 11, 30)))
    assert p[0] == ("De 12/2025 à 11/2026, **36 entreprises** de Béziers sont entrées en procédure collective "
                    "(redressement, sauvegarde ou liquidation) : des défaillances en hausse de 50 % par rapport aux "
                    "12 mois précédents.")
    assert "**360 entreprises ont été créées**, des créations stables" in p[1]
    assert "**10,0 créations pour 1 défaillance**" in p[2]
    assert "**4,5 défaillances pour 10 000 habitants**" in p[3]
    assert V.texte_evolution(-12.4) == "↓ 12 % sur un an"
    assert V.texte_evolution(1.0) == "stable sur un an" and V.texte_evolution(None) == ""


def test_delta_pour_les_indicateurs():
    assert V.delta_metrique(17.2) == "+17 % sur un an"
    assert V.delta_metrique(-8.6) == "-9 % sur un an"
    assert V.delta_metrique(1.0) is None and V.delta_metrique(None) is None
