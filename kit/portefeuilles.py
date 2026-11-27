"""Les portefeuilles de test : `uv run kit portefeuille creer|adresse|solde|doter` (SPEC § 5.1).

Un portefeuille, c'est une clé privée et l'adresse qui en découle. La clé
signe les autorisations de paiement ; l'adresse se donne à qui veut payer.

La clé est tirée au hasard sur la machine, puis rangée hors du dépôt, dans
.agentic-paiements/portefeuilles/ du dossier personnel : elle ne peut pas
partir dans un commit, même par `git add .`. Elle est rangée en clair, et
lisible du seul compte : un choix de simplicité qui ne vaut que parce que ces
jetons n'ont aucune valeur. Elle n'est jamais affichée, ni écrite dans une
trace. Aucune commande n'importe une clé existante : un portefeuille
personnel n'a rien à faire ici.
"""

import os
from pathlib import Path

from kit import RACINE, cle, registre

# Les rôles livrés avec le kit.
ROLES = ("acheteur", "vendeur")


class PortefeuilleRefuse(ValueError):
    """Un rôle inconnu, un portefeuille absent, ou un portefeuille qu'on écraserait."""


def dossier():
    return Path.home() / cle.DOSSIER / "portefeuilles"


def fichier(role):
    if role not in ROLES:
        raise PortefeuilleRefuse(f"le rôle {role!r} n'existe pas ; le kit en connaît deux : {' et '.join(ROLES)}.")
    return dossier() / f"{role}.cle"


def creer(role):
    """Tire une clé au hasard, la range, rend l'adresse. N'écrase jamais un portefeuille existant."""
    from eth_account import Account

    chemin = fichier(role)
    if chemin.exists():
        raise PortefeuilleRefuse(
            f"le portefeuille {role} existe déjà, à l'adresse {adresse(role)} ; le kit ne l'écrase jamais. "
            f"Pour l'adresse : uv run kit portefeuille adresse {role}."
        )
    if chemin.resolve().is_relative_to(RACINE.resolve()):
        raise PortefeuilleRefuse(
            f"le fichier {chemin} serait dans le dépôt, et la clé pourrait partir dans un commit. "
            "Clone le dépôt dans un sous-dossier de ton dossier personnel, puis relance."
        )
    chemin.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    compte_neuf = Account.create()  # 32 octets tirés par le système (os.urandom)
    try:
        # O_EXCL : si un autre programme l'a créé entre-temps, on n'y touche pas.
        # Droits 600 dès la création : à aucun moment un autre compte ne peut le lire.
        descripteur = os.open(chemin, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise PortefeuilleRefuse(f"le portefeuille {role} vient d'être créé par une autre commande.") from None
    with open(descripteur, "w", encoding="utf-8", newline="\n") as sortie:
        sortie.write("0x" + bytes(compte_neuf.key).hex() + "\n")
    return compte_neuf.address


def compte(role):
    """Le compte eth_account du rôle, qui sait signer. PortefeuilleRefuse s'il n'existe pas."""
    from eth_account import Account

    try:
        texte = fichier(role).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        raise PortefeuilleRefuse(
            f"le portefeuille {role} n'existe pas encore. Crée-le : uv run kit portefeuille creer {role}"
        ) from None
    try:
        return Account.from_key(texte)
    except (ValueError, TypeError):
        raise PortefeuilleRefuse(
            f"le fichier {fichier(role)} ne contient pas une clé. Supprime-le, puis relance "
            f"uv run kit portefeuille creer {role} : c'est un portefeuille de test, rien n'est perdu."
        ) from None


def adresse(role):
    return compte(role).address


def existe(role):
    return fichier(role).is_file()


def cles_de_la_machine():
    """Les clés des portefeuilles de cette machine, telles quelles, pour qu'aucune ne sorte."""
    cles = []
    for role in ROLES:
        try:
            texte = fichier(role).read_text(encoding="utf-8").strip()
        except (OSError, UnicodeDecodeError):
            continue
        if len(texte) >= 32:
            cles += [texte, texte.removeprefix("0x")]
    return cles


# --- Les soldes, sur le réseau local -------------------------------------------


def solde(role, reseau):
    """Le solde du rôle, en unités lisibles."""
    return registre.en_texte(registre.solde(registre.lire(reseau), adresse(role), reseau), reseau.decimales)


def doter(role, montant, reseau):
    """Crédite le rôle de montant (« 5 », « 0.5 ») sur le réseau local. Rend le nouveau solde."""
    unites = registre.en_unites(montant, reseau.decimales)
    if unites == 0:
        raise ValueError("un montant nul ne dote rien")
    qui = adresse(role)
    with registre.modifier(reseau) as etat:
        registre.fixer_solde(etat, qui, registre.solde(etat, qui, reseau) + unites, reseau)
    return solde(role, reseau)
