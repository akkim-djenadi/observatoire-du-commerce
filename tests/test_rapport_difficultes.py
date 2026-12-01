from datetime import date

import pandas as pd

import rapport_difficultes as R
import ui_evolution_types as T
from ui_data import Indicateurs

DF = pd.DataFrame([
    {"zone": "Écusson (cœur historique)", "secteur": "Restauration / bars / hôtellerie", "statut": "En redressement judiciaire",
     "nom": "SARL A", "enseigne": "Chez A", "adresse": "1 rue X", "date_jugement": "2026-03-04"},
    {"zone": "Écusson (cœur historique)", "secteur": "Restauration / bars / hôtellerie", "statut": "En liquidation judiciaire",
     "nom": "SAS <B>", "enseigne": None, "adresse": "2 rue Y", "date_jugement": None},
    {"zone": "Faubourgs du centre", "secteur": "Alimentaire", "statut": "En sauvegarde",
     "nom": "C", "enseigne": "", "adresse": "3 rue Z", "date_jugement": "2025-12-01"},
])
IND = Indicateurs(commerces=3, annonces=5, a_accompagner=2, liquidations=1, part_ecusson=2 / 3)


def test_essentiel_sans_evolution():
    p = R.phrases_rapport(DF, IND, None)
    assert p[0].startswith("**3 commerces**") and "(5 annonces)" in p[0]
    assert "**2** peuvent encore être accompagnés" in p[1] and "**1** sont en liquidation" in p[1]
    assert p[2] == "Zone la plus touchée : **Écusson**, avec 2 commerces (67 % des commerces concernés)."
    assert "**restauration / bars / hôtellerie** (2 commerces)" in p[3]
    assert len(p) == 4


def test_essentiel_avec_evolution():
    annonces = pd.DataFrame(
        [("2025-03-01", "Jugement d'ouverture de liquidation judiciaire", "Liquidation judiciaire (ouverture)")] * 4
        + [("2026-03-01", "Jugement d'ouverture de liquidation judiciaire", "Liquidation judiciaire (ouverture)")] * 5,
        columns=["date_parution", "nature", "type"])
    courbe = T.courbe_categories(annonces, date(2025, 1, 1), date(2026, 11, 28), 2025, 2026)
    derniere = R.phrases_rapport(DF, IND, courbe)[-1]
    assert derniere == ("De 2025 à 2026 (du 01/01 au 28/11 de chaque année), les défaillances passent de **4** "
                        "à **5** (+25,0 %).")


def test_liste_echappe_et_met_l_enseigne_en_avant():
    h = R._liste(DF)
    assert "<b>Chez A</b><br><small>SARL A</small>" in h
    assert "SAS &lt;B&gt;" in h and "<script" not in h
    assert "04/03/2026" in h and h.count("<tr>") == 4


def test_html_si_chrome_absent(monkeypatch):
    monkeypatch.setattr(R, "trouver_chrome", lambda: None)
    doc = R.produire("<html>ok</html>", "rapport_test")
    assert (doc.nom_fichier, doc.mime, doc.est_pdf) == ("rapport_test.html", "text/html", False)
    assert doc.contenu == b"<html>ok</html>"


def test_html_si_chrome_echoue(monkeypatch):
    monkeypatch.setattr(R, "trouver_chrome", lambda: "/bin/false")
    def echec(doc, sortie):
        raise RuntimeError("Chrome n'a pas produit de PDF.")
    monkeypatch.setattr(R, "imprimer_pdf", echec)
    assert not R.produire("<html>ok</html>", "rapport_test").est_pdf


def test_adresse_courte_et_raison_sociale_repetee():
    assert R.adresse_courte("1 et 3 rue du Plan d'Agde 34000 Montpellier") == "1 et 3 rue du Plan d'Agde"
    assert R.adresse_courte("Place de la Comédie") == "Place de la Comédie"
    assert R._cellule_commerce("VALOR", "Valor") == "<b>Valor</b>"
    assert R._cellule_commerce("SARL SUPREME", "L'ETAGE") == "<b>L&#x27;ETAGE</b><br><small>SARL SUPREME</small>"
