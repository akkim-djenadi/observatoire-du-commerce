from datetime import date

import pandas as pd
import pytest

import prospection as P
from comparaison import Commune

LATTES = Commune("Lattes", "34129", "34", 17351, ("34970",))
MONTPELLIER = Commune("Montpellier", "34172", "34", 310240, ("34000",))


def _chiffres(commune: Commune = LATTES, **actuel) -> P.ChiffresProcedures:
    base = {"liquidations": 29, "redressements": 15, "sauvegardes": 0, "conversions": 9, "clotures": 31}
    avant = {"liquidations": 18, "redressements": 12, "sauvegardes": 0, "conversions": 7, "clotures": 25}
    return P.ChiffresProcedures(commune, date(2025, 12, 1), date(2026, 11, 30), {**base, **actuel}, avant)


def test_periode_douze_mois_complets():
    assert P.periode(date(2026, 12, 7)) == (date(2024, 12, 1), date(2025, 12, 1), date(2026, 11, 30))
    assert P.periode(date(2027, 1, 3)) == (date(2025, 1, 1), date(2026, 1, 1), date(2026, 12, 31))


def test_repartition_par_fenetre():
    mois = pd.period_range("2024-12", "2026-11", freq="M").to_timestamp()
    serie = pd.Series([1] * 12 + [2] * 12, index=mois)
    assert P.repartir(serie, date(2025, 12, 1)) == (24, 12)


def test_chiffres_derives():
    ch = _chiffres()
    assert (ch.defaillances, ch.defaillances_avant) == (44, 30)
    assert ch.evolution("defaillances") == 46.7
    assert ch.evolution("liquidations") == 61.1
    assert ch.pour_10000 == 25.4
    assert ch.evolution("sauvegardes") is None          # 0 l'an dernier


def test_resume_lisible():
    r = _chiffres().resume()
    assert r.startswith("Lattes (34) · 17 351 habitants · de décembre 2025 à novembre 2026")
    assert "44 défaillances (+46,7 % sur un an, 30 → 44)" in r
    assert "29 liquidations judiciaires" in r and "15 redressements judiciaires" in r
    assert "9 conversions en liquidation" in r and "31 clôtures pour insuffisance d'actif" in r
    assert "25,4 pour 10 000 habitants" in r


def test_mail_elu_avec_les_chiffres_par_type():
    mail = P.rediger_mail(_chiffres(), "elu", mediane=14.8, perimetre="les 34 villes de plus de 10 000 habitants",
                          destinataire="Dupont", civilite="Madame")
    assert mail.objet == "Lattes : 44 entreprises en procédure collective en un an. Agir plus tôt, c'est possible"
    c = mail.corps
    assert c.startswith("Bonjour Madame Dupont,")
    assert "**44 entreprises de Lattes** sont entrées en procédure collective" in c
    assert "**29 liquidations judiciaires** et **15 redressements judiciaires**" in c
    assert "en hausse de 46,7 % par rapport aux 12 mois précédents (30 → 44)" in c
    assert "**25,4 défaillances pour 10 000 habitants**, contre une médiane de 14,8" in c
    assert "9 redressements ont été convertis en liquidation" in c
    assert "Déjà en service à Montpellier, il peut être déployé pour Lattes" in c
    assert "Si vous ne souhaitez plus recevoir de messages de ma part" in c
    assert "destinationmontpellier.fr" in c


def test_mail_montpellier_ne_promet_pas_de_deploiement():
    mail = P.rediger_mail(_chiffres(MONTPELLIER), "elu", mediane=14.8, perimetre="x")
    assert "peut être déployé" not in mail.corps and "Déjà en service à Montpellier" in mail.corps


def test_mail_sans_sauvegarde_ni_destinataire():
    c = P.rediger_mail(_chiffres(), "elu", mediane=None, perimetre="").corps
    assert c.startswith("Bonjour,")
    assert "sauvegarde" not in c.split("Derrière")[0]        # 0 sauvegarde : on n'en parle pas
    assert "médiane" not in c


def test_mail_cci_liste_plusieurs_villes():
    autres = [_chiffres(Commune("Agde", "34003", "34", 29939, ()), liquidations=40, redressements=31)]
    mail = P.rediger_mail(_chiffres(), "cci", mediane=14.8, perimetre="p", autres=autres)
    assert mail.objet == "Repérer plus tôt les commerçants en difficulté : Lattes et Agde en tête"
    assert "- **Lattes** : 44 défaillances (29 liquidations, 15 redressements)" in mail.corps
    assert "- **Agde** : 71 défaillances (40 liquidations, 31 redressements)" in mail.corps


def test_mail_relance_et_cible_inconnue():
    assert "Re :" in P.rediger_mail(_chiffres(), "relance", mediane=None, perimetre="").objet
    with pytest.raises(ValueError):
        P.rediger_mail(_chiffres(), "presse", mediane=None, perimetre="")


def test_petits_nombres_sans_pourcentage_seul():
    ch = P.ChiffresProcedures(LATTES, date(2025, 12, 1), date(2026, 11, 30),
                              {"liquidations": 10, "redressements": 8, "sauvegardes": 0, "conversions": 1, "clotures": 2},
                              {"liquidations": 6, "redressements": 5, "sauvegardes": 0, "conversions": 1, "clotures": 2})
    c = P.rediger_mail(ch, "elu", mediane=None, perimetre="").corps
    assert "passant de 11 à 18" in c and "%" not in c.split("Derrière")[0]


def test_elision_devant_une_voyelle():
    assert P._de("Agde") == "d'Agde" and P._de("Écusson") == "d'Écusson" and P._de("Lattes") == "de Lattes"
    agde = _chiffres(Commune("Agde", "34003", "34", 29939, ()))
    c = P.rediger_mail(agde, "elu", mediane=None, perimetre="").corps
    assert "**44 entreprises d'Agde**" in c and "rapport d'Agde (PDF, 2 pages)" in c
