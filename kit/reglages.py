"""Les réglages de l'équipe : equipe/reglages.toml.

Le kit les lit à chaque commande ; en changer ne demande aucune ligne de code
(SPEC § 5.2). Le réseau est celui de reglages.toml, sauf si une commande en
choisit un autre par --reseau : le kit le note ici, par choisir_reseau(), et
le vendeur comme l'acheteur le lisent par lire(). L'essai, qui lance son
propre facilitator sur un port libre, en note de même l'adresse.

Lire les réglages inscrit aussi le jeton du réseau auprès de la bibliothèque
x402 (reseaux.declarer_jeton) : le vendeur peut alors fixer son prix en dollars.
"""

import tomllib
from dataclasses import dataclass

from kit import RACINE, reseaux

_reseau_choisi = None
_facilitator_choisi = None


class ReglagesIllisibles(ValueError):
    """Un fichier de réglages absent, mal formé, ou un réglage manquant."""


@dataclass(frozen=True)
class Reglages:
    reseau: reseaux.Reseau
    facilitator: str  # l'adresse du facilitator du réseau choisi
    prix: str | None  # le prix de la route payante du vendeur
    port_vendeur: int | None


def choisir_reseau(nom):
    """Le réseau de --reseau, pour toute la commande. ReseauRefuse s'il est hors liste."""
    global _reseau_choisi
    _reseau_choisi = reseaux.choisir(nom) if nom else None


def choisir_facilitator(url):
    """L'adresse du facilitator que l'essai vient de lancer ; None : celle de reglages.toml."""
    global _facilitator_choisi
    _facilitator_choisi = url


def lire(racine=RACINE):
    chemin = racine / "equipe" / "reglages.toml"
    try:
        texte = tomllib.loads(chemin.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ReglagesIllisibles(f"{chemin.name} est absent du dossier equipe/. Récupère-le : git checkout -- equipe/reglages.toml") from None
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as erreur:
        raise ReglagesIllisibles(f"equipe/reglages.toml ne se lit pas ({erreur}). Corrige la ligne indiquée.") from None
    try:
        reseau = _reseau_choisi or reseaux.choisir(texte.get("reseau", ""))
    except reseaux.ReseauRefuse:
        raise reseaux.ReseauRefuse(
            f"equipe/reglages.toml choisit le réseau {texte.get('reseau')!r}, qui n'est pas dans la liste du kit "
            f"({', '.join(reseaux.RESEAUX)}). Écris-y : reseau = \"local\""
        ) from None
    reseaux.declarer_jeton(reseau)
    facilitator = _facilitator_choisi or texte.get("facilitator", {}).get(reseau.nom)
    if not isinstance(facilitator, str):
        raise ReglagesIllisibles(
            f"equipe/reglages.toml ne donne pas l'adresse du facilitator du réseau {reseau.nom}, "
            f"dans sa rubrique [facilitator]. Ajoute la ligne : {reseau.nom} = \"…\""
        )
    vendeur = texte.get("vendeur", {})
    return Reglages(reseau=reseau, facilitator=facilitator, prix=vendeur.get("prix"), port_vendeur=vendeur.get("port"))
