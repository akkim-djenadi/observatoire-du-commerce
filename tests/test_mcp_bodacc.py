import json
import subprocess
import sys
from datetime import date
from pathlib import Path

import mcp_bodacc as M
import prospection as P
from comparaison import Commune
from http_client import SourceIndisponible

LATTES = Commune("Lattes", "34129", "34", 17351, ("34970",))
AGDE = Commune("Agde", "34003", "34", 29939, ("34300",))


def _ch(c: Commune, liq: int) -> P.ChiffresProcedures:
    actuel = {"liquidations": liq, "redressements": 15, "sauvegardes": 0, "conversions": 9, "clotures": 31}
    return P.ChiffresProcedures(c, date(2025, 12, 1), date(2026, 11, 30), actuel, {**actuel, "liquidations": 10})


def test_initialisation_et_liste_des_outils():
    r = M.traiter({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}})
    assert r["result"]["protocolVersion"] == "2025-03-26" and "tools" in r["result"]["capabilities"]
    assert M.traiter({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    outils = M.traiter({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    assert [o["name"] for o in outils] == ["chiffres_bodacc", "rediger_mail_prospection", "classement_villes"]
    assert all(o["inputSchema"]["type"] == "object" for o in outils)


def test_methode_et_outil_inconnus():
    assert M.traiter({"jsonrpc": "2.0", "id": 3, "method": "resources/list"})["error"]["code"] == -32601
    r = M.traiter({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "x", "arguments": {}}})
    assert r["result"]["isError"]


def test_mail_cci_avec_les_villes_du_meme_departement(monkeypatch):
    monkeypatch.setattr(M, "_commune", lambda ville, departement="": LATTES)
    monkeypatch.setattr(P, "chiffres", lambda c, j: _ch(c, 29))
    monkeypatch.setattr(P, "classement", lambda j, deps, pop=10000: [_ch(AGDE, 40), _ch(LATTES, 29)])
    r = M.traiter({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                   "params": {"name": "rediger_mail_prospection", "arguments": {"ville": "Lattes", "cible": "cci"}}})
    texte = r["result"]["content"][0]["text"]
    assert not r["result"]["isError"]
    assert texte.startswith("Objet : Repérer plus tôt les commerçants en difficulté : Lattes et Agde en tête")
    assert "les 2 villes de plus de 10 000 habitants de l'Hérault, du Gard, de l'Aude et des Pyrénées-Orientales" in texte
    assert "Chiffres utilisés :" in texte


def test_source_indisponible_renvoie_une_erreur_lisible(monkeypatch):
    def panne(ville, departement=""):
        raise SourceIndisponible("BODACC ne répond pas")
    monkeypatch.setattr(M, "_commune", panne)
    r = M.appeler("chiffres_bodacc", {"ville": "Lattes"})
    assert r["isError"] and "BODACC ne répond pas" in r["content"][0]["text"]


def test_perimetre():
    assert M._perimetre(("34",), 10000, 12) == "les 12 villes de plus de 10 000 habitants de l'Hérault"
    assert M._perimetre(("34", "30"), 10000, 20).endswith("de l'Hérault et du Gard")


def test_serveur_en_ligne_de_commande():
    entree = "\n".join(json.dumps(m) for m in [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        "pas un objet",
    ]) + "\n{pas du json\n"
    sortie = subprocess.run([sys.executable, str(Path(M.__file__))], input=entree, capture_output=True, text=True,
                            timeout=30, check=True).stdout.splitlines()
    reponses = [json.loads(l) for l in sortie]
    assert [r.get("id") for r in reponses] == [1, 2, None, None]
    assert [r["error"]["code"] for r in reponses[2:]] == [-32600, -32700]
