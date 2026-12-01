from vue_accueil import carte_score


def test_carte_score_baisse():
    h = carte_score(62.8, -4.6, "dynamique")
    assert "63<span>/100</span>" in h
    assert "width:63%" in h
    assert "ocm-baisse" in h and "↓ 5 points sur un an" in h
    assert "Niveau <strong>dynamique</strong>" in h


def test_carte_score_stable_hausse_et_sans_historique():
    assert "stable sur un an" in carte_score(50, 0.4, "à surveiller")
    assert "↑ 1 point sur un an" not in carte_score(50, 1.4, "à surveiller")   # sous le seuil de stabilité
    assert "↑ 3 points sur un an" in carte_score(50, 3.2, "à surveiller")
    assert "ocm-score-delta" not in carte_score(50, None, "à surveiller")


def test_carte_score_echappe_et_borne_la_jauge():
    h = carte_score(120, None, "<b>x</b>")
    assert "width:100%" in h and "&lt;b&gt;" in h


def test_carte_generique_sans_jauge():
    from vue_accueil import carte
    h = carte("Défaillances · de 12/2025 à 11/2026", "1 234", ligne="soit **4,5** pour 10 000 habitants",
              evolution="↓ 12 % sur un an")
    assert "ocm-jauge" not in h and "1 234" in h
    assert "soit <strong>4,5</strong> pour 10 000 habitants" in h
    assert "ocm-baisse" in h
    assert "ocm-stable" in carte("x", "1", evolution="stable sur un an")
