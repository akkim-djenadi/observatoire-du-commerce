"""Serveur MCP « BODACC » : chiffres des procédures collectives d'une commune et mails de prospection rédigés avec.

Protocole MCP (JSON-RPC 2.0, une ligne par message sur l'entrée et la sortie standard), sans dépendance externe.
Brancher dans Claude Code :   claude mcp add --scope user bodacc -- python3 /chemin/vers/mcp_bodacc.py
"""
import json
import logging
import sys
from datetime import date
from typing import Any, Callable

import comparaison as C
import prospection as P
from http_client import SourceIndisponible

log = logging.getLogger("mcp_bodacc")
VERSION_PROTOCOLE = "2025-06-18"
DE_DEPARTEMENT = {"34": "de l'Hérault", "30": "du Gard", "11": "de l'Aude", "66": "des Pyrénées-Orientales"}
INSTRUCTIONS = (
    "Chiffres officiels du BODACC (procédures collectives) par commune : défaillances, liquidations, redressements, "
    "sauvegardes, conversions en liquidation, clôtures pour insuffisance d'actif, sur les 12 derniers mois complets "
    "et les 12 mois précédents. Pour rédiger un mail de prospection à un élu ou une CCI, appeler "
    "rediger_mail_prospection : les chiffres y sont déjà insérés. Ne jamais inventer de chiffres : n'utiliser que "
    "ceux renvoyés par ces outils."
)

OUTILS = [
    {
        "name": "chiffres_bodacc",
        "description": "Chiffres BODACC d'une commune sur les 12 derniers mois complets : défaillances (et leur "
                       "évolution sur un an), liquidations, redressements, sauvegardes, conversions en liquidation, "
                       "clôtures pour insuffisance d'actif, défaillances pour 10 000 habitants.",
        "inputSchema": {"type": "object", "properties": {
            "ville": {"type": "string", "description": "Nom de la commune, ex. « Lattes »"},
            "departement": {"type": "string", "description": "Numéro de département pour lever une homonymie, ex. « 34 »"},
        }, "required": ["ville"]},
    },
    {
        "name": "rediger_mail_prospection",
        "description": "Rédige un mail (objet + corps) pour proposer destinationmontpellier.fr à un élu, une CCI ou "
                       "une intercommunalité, avec les chiffres BODACC du jour de la commune (défaillances, "
                       "liquidations, redressements…) et la médiane régionale. Les [crochets] restants sont à compléter.",
        "inputSchema": {"type": "object", "properties": {
            "ville": {"type": "string", "description": "Commune visée"},
            "cible": {"type": "string", "enum": list(P.CIBLES),
                      "description": "elu (maire, adjoint au commerce, manager de centre-ville), cci, interco, relance"},
            "destinataire": {"type": "string", "description": "Nom du destinataire (facultatif)"},
            "civilite": {"type": "string", "description": "Madame ou Monsieur (facultatif)"},
            "autres_villes": {"type": "array", "items": {"type": "string"},
                              "description": "Pour une CCI : autres communes à citer. Par défaut, les deux plus "
                                             "touchées du même département."},
            "interco": {"type": "string", "description": "Nom de l'intercommunalité (cible interco)"},
            "departement": {"type": "string", "description": "Numéro de département pour lever une homonymie"},
        }, "required": ["ville"]},
    },
    {
        "name": "classement_villes",
        "description": "Classe les communes de plus de N habitants de quelques départements par défaillances pour "
                       "10 000 habitants (12 derniers mois), avec l'évolution sur un an et la médiane : pour choisir "
                       "à qui écrire en premier.",
        "inputSchema": {"type": "object", "properties": {
            "departements": {"type": "array", "items": {"type": "string"},
                             "description": "Numéros de département, par défaut 34, 30, 11, 66"},
            "population_min": {"type": "integer", "description": "Population minimale, par défaut 10 000"},
            "limite": {"type": "integer", "description": "Nombre de communes affichées, par défaut 15"},
        }},
    },
]


def _commune(ville: str, departement: str = "") -> C.Commune:
    if departement:
        candidates = [c for c in C.suggerer_communes(ville, limite=20) if c.departement == departement.strip()]
        exactes = [c for c in candidates if C.normaliser_nom(c.nom) == C.normaliser_nom(ville)]
        if exactes or candidates:
            return (exactes or candidates)[0]
        raise ValueError(f"Aucune commune « {ville} » dans le département {departement}")
    return C.chercher_commune(ville)


def _perimetre(departements: tuple[str, ...], population_min: int, nombre: int) -> str:
    """« les 34 villes de plus de 10 000 habitants de l'Hérault, du Gard, de l'Aude et des Pyrénées-Orientales »."""
    noms = [DE_DEPARTEMENT.get(d, f"du département {d}") for d in departements]
    liste = noms[0] if len(noms) == 1 else ", ".join(noms[:-1]) + " et " + noms[-1]
    return f"les {nombre} villes de plus de {P._n(population_min)} habitants {liste}"


def chiffres_bodacc(ville: str, departement: str = "") -> str:
    return P.chiffres(_commune(ville, departement), date.today()).resume()


def rediger_mail_prospection(ville: str, cible: str = "elu", destinataire: str = "", civilite: str = "",
                             autres_villes: list[str] | None = None, interco: str = "", departement: str = "") -> str:
    commune = _commune(ville, departement)
    aujourd_hui = date.today()
    ch = P.chiffres(commune, aujourd_hui)
    deps = P.DEPARTEMENTS_DEFAUT if commune.departement in P.DEPARTEMENTS_DEFAUT else (commune.departement,)
    tous = P.classement(aujourd_hui, deps)
    mediane = P.mediane(tous)
    perimetre = _perimetre(deps, P.POPULATION_MIN_DEFAUT, len(tous))
    autres: list[P.ChiffresProcedures] = []
    if cible == "cci":
        if autres_villes:
            autres = [P.chiffres(_commune(v), aujourd_hui) for v in autres_villes]
        else:
            autres = [x for x in tous if x.commune.departement == commune.departement
                      and x.commune.code_insee != commune.code_insee][:2]
    mail = P.rediger_mail(ch, cible, mediane, perimetre, destinataire, civilite, autres, interco)
    return mail.texte() + "\n\n---\nChiffres utilisés :\n" + ch.resume()


def classement_villes(departements: list[str] | None = None, population_min: int = P.POPULATION_MIN_DEFAUT,
                      limite: int = 15) -> str:
    deps = tuple(departements or P.DEPARTEMENTS_DEFAUT)
    tous = P.classement(date.today(), deps, population_min)
    med = P.mediane(tous)
    lignes = [f"Médiane : {P._d(med) if med is not None else '—'} défaillances pour 10 000 habitants "
              f"({len(tous)} communes, {tous[0].periode_texte if tous else ''})", "",
              "| Ville | Dép. | Défaillances | Liquidations | Redressements | Évolution | Pour 10 000 hab. | Priorité |",
              "|---|---|---|---|---|---|---|---|"]
    for ch in tous[:limite]:
        evol = ch.evolution("defaillances")
        haut = med is not None and (ch.pour_10000 or 0) >= med
        hausse = evol is not None and evol >= 10
        priorite = "Haute" if haut and hausse else "Moyenne" if haut or hausse else "Basse"
        lignes.append(f"| {ch.commune.nom} | {ch.commune.departement} | {ch.defaillances} | "
                      f"{ch.actuel['liquidations']} | {ch.actuel['redressements']} | "
                      f"{P._pct(evol) if evol is not None else '—'} ({ch.defaillances_avant} → {ch.defaillances}) | "
                      f"{P._d(ch.pour_10000) if ch.pour_10000 is not None else '—'} | {priorite} |")
    lignes.append("\nPriorité haute : au-dessus de la médiane ET hausse d'au moins 10 % sur un an.")
    return "\n".join(lignes)


FONCTIONS: dict[str, Callable[..., str]] = {
    "chiffres_bodacc": chiffres_bodacc,
    "rediger_mail_prospection": rediger_mail_prospection,
    "classement_villes": classement_villes,
}


def _texte(texte: str, erreur: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": texte}], "isError": erreur}


def appeler(nom: str, arguments: dict[str, Any]) -> dict[str, Any]:
    fonction = FONCTIONS.get(nom)
    if fonction is None:
        return _texte(f"Outil inconnu : {nom}", erreur=True)
    try:
        return _texte(fonction(**arguments))
    except (ValueError, TypeError, SourceIndisponible) as exc:
        return _texte(f"Erreur : {exc}", erreur=True)


def traiter(message: dict[str, Any]) -> dict[str, Any] | None:
    """Réponse JSON-RPC à un message ; None pour une notification (pas d'identifiant)."""
    ident, methode, params = message.get("id"), message.get("method"), message.get("params") or {}
    if ident is None:
        return None
    if methode == "initialize":
        resultat = {"protocolVersion": params.get("protocolVersion") or VERSION_PROTOCOLE,
                    "capabilities": {"tools": {}}, "serverInfo": {"name": "bodacc", "version": "1.0.0"},
                    "instructions": INSTRUCTIONS}
    elif methode == "ping":
        resultat = {}
    elif methode == "tools/list":
        resultat = {"tools": OUTILS}
    elif methode == "tools/call":
        resultat = appeler(params.get("name", ""), params.get("arguments") or {})
    else:
        return {"jsonrpc": "2.0", "id": ident, "error": {"code": -32601, "message": f"Méthode inconnue : {methode}"}}
    return {"jsonrpc": "2.0", "id": ident, "result": resultat}


def main() -> None:
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING, format="%(levelname)s %(message)s")
    for ligne in sys.stdin:
        if not ligne.strip():
            continue
        try:
            message = json.loads(ligne)
        except json.JSONDecodeError as exc:
            message, reponse = None, {"jsonrpc": "2.0", "id": None,
                                      "error": {"code": -32700, "message": f"JSON invalide : {exc}"}}
        if message is not None and not isinstance(message, dict):
            message, reponse = None, {"jsonrpc": "2.0", "id": None,
                                      "error": {"code": -32600, "message": "Requête invalide : objet JSON attendu"}}
        if message is not None:
            try:
                reponse = traiter(message)
            except Exception as exc:  # noqa: BLE001 — le serveur ne doit jamais s'arrêter sur une requête
                log.exception("Erreur inattendue")
                reponse = {"jsonrpc": "2.0", "id": message.get("id"), "error": {"code": -32603, "message": str(exc)}}
        if reponse is not None:
            sys.stdout.write(json.dumps(reponse, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
