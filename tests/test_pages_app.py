import logging

import pytest
from streamlit.runtime.scriptrunner_utils.exceptions import StopException

import pages_app


class _Page:
    title = "Essai"

    def __init__(self, erreur: BaseException | None) -> None:
        self.erreur = erreur

    def run(self) -> None:
        if self.erreur:
            raise self.erreur


def test_erreur_imprevue_journalisee_sans_planter(caplog):
    with caplog.at_level(logging.ERROR, logger="app"):
        pages_app.afficher(_Page(ValueError("colonne absente")))
    assert "Erreur dans la page « Essai »" in caplog.text and "colonne absente" in caplog.text


def test_arret_volontaire_de_streamlit_non_intercepte():
    with pytest.raises(StopException):
        pages_app.afficher(_Page(StopException()))


def test_page_normale():
    pages_app.afficher(_Page(None))
