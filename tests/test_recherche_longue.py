"""Recherche sur plusieurs années : l'API limite le débit et des fils secondaires écrivent dans le journal."""
import json
import logging
import threading

import pytest
from streamlit.testing.v1 import AppTest

import entreprises as E
from http_client import SourceIndisponible
from vue_centre import EtapesHandler


class _Zone:
    def __init__(self) -> None:
        self.lignes: list[str] = []

    def write(self, texte: str) -> None:
        self.lignes.append(texte)


def _record(message: str) -> logging.LogRecord:
    return logging.LogRecord("x", logging.WARNING, "f", 1, message, (), None)


def test_journal_ignore_les_messages_des_autres_fils():
    zone = _Zone()
    handler = EtapesHandler(zone)
    handler.handle(_record("fil principal"))
    fil = threading.Thread(target=lambda: handler.handle(_record("autre fil")))
    fil.start()
    fil.join()
    assert zone.lignes == ["fil principal"]


SCRIPT_LIMITE = """
import logging, tempfile
from pathlib import Path
import requests
import streamlit as st
import entreprises, http_client
from unittest import mock
from vue_centre import EtapesHandler

appels = []
def faux(method, url, **k):
    appels.append(url)
    r = requests.Response()
    r.status_code = 429 if len(appels) == 2 else 200
    r._content = b'{"results": []}'
    return r

with st.status("Recherche", expanded=True) as status:
    h = EtapesHandler(status)
    racine = logging.getLogger()
    racine.addHandler(h)
    racine.setLevel(logging.INFO)
    try:
        with mock.patch.object(http_client.requests, "request", faux), \\
                mock.patch.object(http_client, "attente_429", lambda r, e: 0.0), \\
                mock.patch.object(entreprises, "ENTREPRISES_PAUSE_S", 0.0):
            f = entreprises.fetch_fiches({str(i) for i in range(10)}, Path(tempfile.mkdtemp()) / "c.json")
        st.text(f"{len(f)} fiches")
    finally:
        racine.removeHandler(h)
"""


def test_debit_limite_par_l_api_ne_fait_pas_planter_la_page():
    at = AppTest.from_string(SCRIPT_LIMITE, default_timeout=30).run()
    assert not at.exception
    assert [t.value for t in at.text] == ["10 fiches"]


def test_fiches_gardees_si_la_recherche_est_interrompue(monkeypatch, tmp_path):
    cache = tmp_path / "entreprises.json"

    def fetch(siren: str) -> E.FicheEntreprise:
        if siren == "130":
            raise RuntimeError("interruption")
        return E.FicheEntreprise(siren=siren)

    monkeypatch.setattr(E, "fetch_fiche", fetch)
    monkeypatch.setattr(E, "ENTREPRISES_PAUSE_S", 0.0)
    with pytest.raises(RuntimeError):
        E.fetch_fiches({str(i) for i in range(100, 160)}, cache)
    assert {str(i) for i in range(100, 130)} <= set(json.loads(cache.read_text(encoding="utf-8")))


def test_une_source_indisponible_n_arrete_pas_les_autres(monkeypatch, tmp_path):
    def fetch(siren: str) -> E.FicheEntreprise:
        if siren == "2":
            raise SourceIndisponible("HTTP 429")
        return E.FicheEntreprise(siren=siren)

    monkeypatch.setattr(E, "fetch_fiche", fetch)
    monkeypatch.setattr(E, "ENTREPRISES_PAUSE_S", 0.0)
    assert set(E.fetch_fiches({"1", "2", "3"}, tmp_path / "c.json")) == {"1", "3"}
