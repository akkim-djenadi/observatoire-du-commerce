import json
import threading
import time

import entreprises as E
from http_client import SourceIndisponible


def test_fiches_en_parallele_avec_cache_et_erreurs(monkeypatch, tmp_path):
    cache = tmp_path / "entreprises.json"
    cache.write_text(json.dumps({"111": {"siren": "111", "naf": "56.10A"}}), encoding="utf-8")
    appels, fils = [], set()

    def faux_fetch(siren):
        appels.append(siren)
        fils.add(threading.get_ident())
        time.sleep(0.02)
        if siren == "333":
            raise SourceIndisponible("API indisponible")
        return E.FicheEntreprise(siren=siren, naf="47.11B")

    monkeypatch.setattr(E, "fetch_fiche", faux_fetch)
    monkeypatch.setattr(E, "ENTREPRISES_PAUSE_S", 0.0)
    fiches = E.fetch_fiches({"111", "222", "333", "444", ""}, cache)
    assert sorted(appels) == ["222", "333", "444"]              # 111 vient du cache, "" est ignoré
    assert set(fiches) == {"111", "222", "444"}                 # 333 en erreur : absent, sans tout bloquer
    assert fiches["111"].naf == "56.10A" and fiches["222"].naf == "47.11B"
    assert set(json.loads(cache.read_text(encoding="utf-8"))) == {"111", "222", "444"}
    assert len(fils) > 1                                        # vraiment en parallèle


def test_cadence_espace_les_departs_entre_fils():
    cadence = E.Cadence(0.05)
    departs, verrou = [], threading.Lock()

    def tache():
        cadence.attendre()
        with verrou:
            departs.append(time.monotonic())

    fils = [threading.Thread(target=tache) for _ in range(5)]
    for f in fils:
        f.start()
    for f in fils:
        f.join()
    departs.sort()
    ecarts = [b - a for a, b in zip(departs, departs[1:])]
    assert min(ecarts) >= 0.045
