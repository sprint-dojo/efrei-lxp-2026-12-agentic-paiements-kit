"""La commande `uv run kit` : une seule entrée, un verbe par action.

Codes de sortie : 0 pour une réussite, 1 pour un échec. Une erreur
inattendue s'affiche en une phrase ; --detail montre la trace Python.
"""

import platform
import re
import sys
import traceback
from importlib.metadata import requires, version

from kit import cle, controle, pousser

NOM_DU_PAQUET = "agentic-paiements-kit"

AIDE = """Kit Agentic Payments. Usage : uv run kit <commande>

  installer                 installe Python et les dépendances du kit ; ne demande rien
  controle                  vérifie l'installation point par point
  controle --hors-ligne     la même chose, sans sortir de la machine
  cle                       enregistre ou remplace la clé du modèle
  pousser                   envoie les traces vers le dépôt de l'équipe

Ajoute --detail à une commande pour voir le détail d'une erreur inattendue ;
pour pousser, ce que git a répondu."""


def regler_console():
    """Écrit en UTF-8 sur les trois systèmes, pour que les accents passent sous Windows."""
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8", errors="replace")


def dependances():
    """« nom version » pour chaque dépendance d'exécution du kit, d'après sa déclaration dans pyproject.toml."""
    noms = []
    for exigence in requires(NOM_DU_PAQUET) or []:
        if "extra ==" in exigence:
            continue  # une dépendance facultative, que le kit n'installe pas
        noms.append(re.match(r"[A-Za-z0-9._-]+", exigence).group())
    return [f"{nom} {version(nom)}" for nom in noms]


def installer(arguments, options):
    """Python et les dépendances sont déjà installés par `uv run` : on le confirme. Rien n'est demandé."""
    print("Installation du kit Agentic Payments")
    print(f"  OK     Python {platform.python_version()}")
    print(f"  OK     dépendances : {', '.join(dependances()) or 'aucune, la bibliothèque standard suffit'}")
    print("Installation terminée. Étape suivante : uv run kit controle")
    return 0


def verifier(arguments, options):
    return controle.controler(hors_ligne="--hors-ligne" in options)


def enregistrer_cle(arguments, options):
    return cle.commande()


def envoyer(arguments, options):
    return pousser.pousser(detail="--detail" in options)


# Chaque verbe : la fonction qui le traite, et les options qu'il accepte.
VERBES = {
    "installer": (installer, []),
    "controle": (verifier, ["--hors-ligne"]),
    "cle": (enregistrer_cle, []),
    "pousser": (envoyer, ["--detail"]),
}


def separer(verbe, mots, permises):
    """(arguments, options) ; options vaut {nom : True}. Rend un message à la place si l'appel ne va pas."""
    arguments, options = [], {}
    for mot in mots:
        if not mot.startswith("--"):
            arguments.append(mot)
        elif mot not in permises:
            return f"Option inconnue pour {verbe} : {mot}. Lance uv run kit pour voir les options."
        else:
            options[mot] = True
    return arguments, options


def main(argv=None):
    regler_console()
    arguments = sys.argv[1:] if argv is None else list(argv)
    detail = "--detail" in arguments
    arguments = [a for a in arguments if a != "--detail"]
    if not arguments or arguments[0] in ("-h", "--help", "aide"):
        print(AIDE)
        return 0
    verbe, mots = arguments[0], arguments[1:]
    if verbe not in VERBES:
        print(f"Commande inconnue : {verbe}. Voici les commandes du kit.\n")
        print(AIDE)
        return 1
    fonction, permises = VERBES[verbe]
    lus = separer(verbe, mots, permises)
    if isinstance(lus, str):
        print(lus)
        return 1
    if lus[0]:
        print(f"Argument en trop pour {verbe} : {' '.join(lus[0])}. Lance uv run kit pour voir l'usage.")
        return 1
    if detail and "--detail" in permises:
        lus[1]["--detail"] = True  # ce verbe s'en sert aussi : pousser y montre ce que git a répondu
    try:
        return fonction(*lus)
    except KeyboardInterrupt:
        print("\nInterrompu.")
        return 1
    except Exception as erreur:
        if detail:
            traceback.print_exc()
        else:
            print(f"Erreur inattendue : {erreur}")
            print("Relance la même commande avec --detail, et montre le résultat à l'animateur.")
        return 1
