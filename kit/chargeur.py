"""Charger le travail de l'équipe : equipe/vendeur.py et equipe/acheteur.py.

Le kit ne connaît de ce travail que deux choses (SPEC § 5.4) : la fonction
payer(url) de l'acheteur, et l'application web app du vendeur. Chaque
chargement relit le fichier : une modification se voit à la commande suivante.
"""

import importlib.util
import sys
import traceback

from kit import RACINE


class ChargementImpossible(Exception):
    """Un fichier de equipe/ absent, ou qui lève une erreur dès qu'on le charge."""


def charger(nom, racine=RACINE):
    """Le module equipe/<nom>.py, chargé à neuf."""
    chemin = racine / "equipe" / f"{nom}.py"
    if not chemin.is_file():
        raise ChargementImpossible(f"equipe/{nom}.py est absent. Récupère celui du kit : git checkout -- equipe/{nom}.py")
    spec = importlib.util.spec_from_file_location(f"equipe_{nom}", chemin)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception as erreur:
        ligne = next((f.lineno for f in reversed(traceback.extract_tb(erreur.__traceback__)) if f.filename == str(chemin)),
                     getattr(erreur, "lineno", None))
        ou = f", ligne {ligne}" if ligne else ""
        raise ChargementImpossible(
            f"equipe/{nom}.py ne se charge pas{ou} : {type(erreur).__name__} : {erreur}. "
            "Corrige-le, ou relance la commande avec --detail pour voir la trace."
        ) from erreur
    sys.modules[spec.name] = module
    return module
