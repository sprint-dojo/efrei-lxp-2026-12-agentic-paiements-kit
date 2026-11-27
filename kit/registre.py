"""Le registre du réseau local : local/registre.json, un fichier qu'on peut ouvrir.

Il tient lieu de chaîne pour le réseau local (SPEC § 5.3) : les soldes par
adresse, et les autorisations déjà réglées. Les montants y sont écrits en
unités lisibles, « 4.99 » pour quatre jetons et 99 centièmes. Supprimer le
fichier remet le réseau local à zéro. Il n'est jamais versionné.

Deux programmes peuvent l'écrire au même moment : le facilitator de poche
quand il règle, uv run kit portefeuille doter quand il crédite. Chacun prend
le verrou, relit le fichier, le modifie, le réécrit d'un coup, puis rend le
verrou : aucune écriture n'en écrase une autre.
"""

import json
import os
import secrets
import time
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation
from pathlib import Path

from kit import RACINE

# Le dossier du réseau local. La variable sert aux tests : chacun a le sien.
VARIABLE = "AGENTIC_PAIEMENTS_LOCAL"

# Un verrou plus vieux que cela vient d'un programme arrêté net : on le lève.
VERROU_ABANDONNE_S = 30


class RegistreIllisible(ValueError):
    """Le fichier existe mais ne se lit pas, ou le verrou ne se libère pas."""


def dossier():
    return Path(os.environ.get(VARIABLE) or RACINE / "local")


def fichier():
    return dossier() / "registre.json"


# --- Les montants -------------------------------------------------------------


def en_unites(texte, decimales):
    """« 4.99 » en plus petites unités du jeton (4990000 pour six décimales). ValueError sinon."""
    try:
        montant = Decimal(str(texte).strip())
    except InvalidOperation:
        raise ValueError(f"{texte!r} n'est pas un montant") from None
    unites = montant.scaleb(decimales)
    if not montant.is_finite() or montant < 0 or unites != unites.to_integral_value():
        raise ValueError(f"{texte!r} n'est pas un montant positif à {decimales} décimales au plus")
    return int(unites)


def en_texte(unites, decimales):
    """4990000 en « 4.99 », pour six décimales."""
    return format(Decimal(unites).scaleb(-decimales).normalize(), "f")


# --- Lire et écrire -----------------------------------------------------------


def vide(reseau):
    return {"reseau": reseau.identifiant, "jeton": reseau.symbole, "soldes": {}, "reglees": []}


def lire(reseau):
    """Le contenu du registre ; un registre vide s'il n'existe pas encore."""
    try:
        texte = fichier().read_text(encoding="utf-8")
    except FileNotFoundError:
        return vide(reseau)
    illisible = RegistreIllisible(
        f"le registre du réseau local ({fichier()}) ne se lit pas. Supprime-le pour "
        "repartir de zéro, puis dote de nouveau tes portefeuilles."
    )
    try:
        registre = json.loads(texte)
        for montant in registre["soldes"].values():
            en_unites(montant, reseau.decimales)
        if not isinstance(registre["reglees"], list) or registre["reseau"] != reseau.identifiant:
            raise illisible
    except (ValueError, KeyError, TypeError, AttributeError):
        raise illisible from None
    return registre


def ecrire(registre):
    """Réécrit le registre d'un coup : un fichier écrit à moitié ne passe jamais pour le registre."""
    fichier().parent.mkdir(parents=True, exist_ok=True)
    provisoire = fichier().with_name(f".registre-{secrets.token_hex(4)}.json")
    provisoire.write_text(json.dumps(registre, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    try:
        for _ in range(100):
            try:
                os.replace(provisoire, fichier())
                return
            except PermissionError:  # sous Windows, un lecteur a le fichier ouvert à cet instant
                time.sleep(0.02)
        raise RegistreIllisible(f"le registre du réseau local ({fichier()}) reste ouvert ailleurs. Relance la commande.")
    finally:
        provisoire.unlink(missing_ok=True)


@contextmanager
def verrou(attente_s=10):
    """Le droit d'écrire au registre, pour un seul programme à la fois."""
    chemin = dossier() / "registre.verrou"
    chemin.parent.mkdir(parents=True, exist_ok=True)
    limite = time.monotonic() + attente_s
    while True:
        try:
            os.close(os.open(chemin, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
            break
        except FileExistsError:
            try:
                if time.time() - chemin.stat().st_mtime > VERROU_ABANDONNE_S:
                    chemin.unlink(missing_ok=True)
                    continue
            except FileNotFoundError:
                continue
            if time.monotonic() > limite:
                raise RegistreIllisible(
                    f"le registre du réseau local est occupé depuis {attente_s} secondes. Relance la commande ; "
                    f"si cela dure, supprime {chemin}."
                ) from None
            time.sleep(0.02)
    try:
        yield
    finally:
        chemin.unlink(missing_ok=True)


@contextmanager
def modifier(reseau):
    """with registre.modifier(reseau) as r : … ; r est réécrit en sortie, sauf si le bloc lève une exception."""
    with verrou():
        registre = lire(reseau)
        yield registre
        ecrire(registre)


# --- Les soldes ---------------------------------------------------------------


def cle_d_adresse(adresse):
    """Une adresse s'écrit en majuscules ou en minuscules : le registre la range en minuscules."""
    return adresse.lower()


def solde(registre, adresse, reseau):
    """Le solde d'une adresse, en plus petites unités."""
    return en_unites(registre["soldes"].get(cle_d_adresse(adresse), "0"), reseau.decimales)


def fixer_solde(registre, adresse, unites, reseau):
    registre["soldes"][cle_d_adresse(adresse)] = en_texte(unites, reseau.decimales)
