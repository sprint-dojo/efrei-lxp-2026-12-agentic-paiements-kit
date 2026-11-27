"""Outils communs aux tests : copier le kit ailleurs et l'y faire tourner, garder la machine.

Chaque test a son propre faux dossier personnel, vide, et son propre registre
du réseau local : aucun ne lit ni n'écrit les clés réelles de la machine, ni
ses portefeuilles, ni son réseau local. Un garde-réseau fait échouer toute
connexion hors de la machine ; les connexions locales restent permises
(SPEC § 5.6).
"""

import ipaddress
import os
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from kit import RACINE, cle, portefeuilles, reglages, registre
from kit.reseaux import LOCAL

# Une fausse clé, construite par morceaux : aucun fichier du dépôt ne contient
# le motif d'une clé en toutes lettres.
FAUSSE_CLE = "sk-" + "ant-api03-" + "AbCd1234" * 10

# Le vrai dossier personnel, lu avant que chaque test ne le remplace.
VRAI_DOSSIER_PERSONNEL = Path.home()

# Lance la commande kit depuis le dossier courant, après avoir vérifié que
# c'est bien le kit de ce dossier qui est importé, et pas celui du dépôt.
LANCEUR = (
    "import pathlib, sys, kit; "
    "assert pathlib.Path(kit.__file__).resolve().parent.parent == pathlib.Path.cwd().resolve(); "
    "from kit.cli import main; sys.exit(main(sys.argv[1:]))"
)


def copier_kit(destination):
    """Copie dans destination ce qu'il faut pour faire tourner le kit, sans .git."""
    shutil.copytree(RACINE / "kit", destination / "kit", ignore=shutil.ignore_patterns("__pycache__", "tests"))
    shutil.copytree(RACINE / "equipe", destination / "equipe", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy2(RACINE / "equipe.toml", destination / "equipe.toml")
    return destination


def lancer_kit(dossier, *arguments, env=None):
    """Lance `kit <arguments>` dans dossier ; rend le code de sortie et la sortie décodée."""
    resultat = subprocess.run(
        [sys.executable, "-c", LANCEUR, *arguments],
        cwd=dossier,
        capture_output=True,
        stdin=subprocess.DEVNULL,  # pas de terminal : le kit ne peut rien demander
        env=env or os.environ.copy(),
    )
    return resultat.returncode, resultat.stdout.decode("utf-8") + resultat.stderr.decode("utf-8")


@pytest.fixture(autouse=True)
def faux_dossier_personnel(tmp_path, monkeypatch):
    """Chaque test a son propre dossier personnel, vide, son propre registre, et aucune variable de clé.

    HOME sert sous macOS et Linux, USERPROFILE sous Windows : le kit lancé par
    lancer_kit, et git, voient le même faux dossier. La variable du registre
    passe de même aux commandes lancées par lancer_kit.
    """
    maison = tmp_path / "maison"
    maison.mkdir()
    monkeypatch.setenv("HOME", str(maison))
    monkeypatch.setenv("USERPROFILE", str(maison))
    monkeypatch.setenv(registre.VARIABLE, str(tmp_path / "local"))
    monkeypatch.setattr(cle, "interactif", lambda: False)
    monkeypatch.delenv(cle.VARIABLE, raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    reglages.choisir_reseau(None)
    yield maison
    reglages.choisir_reseau(None)


@pytest.fixture
def portefeuilles_dotes():
    """Les deux portefeuilles, dans le faux dossier personnel ; l'acheteur doté de 5 sur le réseau local du test."""
    adresses = {role: portefeuilles.creer(role) for role in portefeuilles.ROLES}
    portefeuilles.doter("acheteur", "5", LOCAL)
    return adresses


@pytest.fixture
def cle_enregistree():
    """La fausse clé, rangée dans le faux dossier personnel du test."""
    return cle.enregistrer(FAUSSE_CLE)


# --- Le garde-réseau ----------------------------------------------------------


CONNEXION_REELLE = socket.socket.connect
CONNEXION_REELLE_EX = socket.socket.connect_ex


def locale(prise, adresse):
    """Vrai si la connexion reste sur la machine : 127.0.0.1, ::1, localhost, ou une prise du système."""
    if getattr(socket, "AF_UNIX", None) is not None and prise.family == socket.AF_UNIX:
        return True
    if not isinstance(adresse, tuple):
        return False
    if adresse[0] == "localhost":
        return True
    try:
        return ipaddress.ip_address(adresse[0]).is_loopback
    except ValueError:
        return False  # un nom à résoudre : il pourrait mener n'importe où


def refuser_le_reseau(prise, adresse, *arguments):
    # Sous Windows, Python relie deux prises de la machine entre elles pour ses
    # propres besoins (socket.socketpair, dans asyncio) : ce n'est pas le réseau.
    if locale(prise, adresse):
        return CONNEXION_REELLE(prise, adresse, *arguments)
    raise RuntimeError(f"Un test a tenté une connexion hors de la machine, vers {adresse!r}.")


def refuser_le_reseau_ex(prise, adresse, *arguments):
    if locale(prise, adresse):
        return CONNEXION_REELLE_EX(prise, adresse, *arguments)
    raise RuntimeError(f"Un test a tenté une connexion hors de la machine, vers {adresse!r}.")


@pytest.fixture(autouse=True)
def garde_reseau(monkeypatch):
    monkeypatch.setattr(socket.socket, "connect", refuser_le_reseau)
    monkeypatch.setattr(socket.socket, "connect_ex", refuser_le_reseau_ex)
