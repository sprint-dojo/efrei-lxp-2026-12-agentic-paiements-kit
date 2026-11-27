"""Portefeuilles et réseaux : clé hors du dépôt, jamais affichée, jamais écrasée ; liste fermée des réseaux.

Chaque test a son faux dossier personnel et son registre du réseau local
(conftest.py) : aucun ne touche aux portefeuilles réels de la machine.
"""

import os
import re
import shutil
import stat
import subprocess
import threading

import pytest
from eth_account import Account

from kit import RACINE, cli, controle, portefeuilles, registre, reseaux, traces
from kit.reseaux import LOCAL

from conftest import copier_kit


def la_cle(role):
    return portefeuilles.fichier(role).read_text(encoding="utf-8").strip()


def formes(cle):
    """Toutes les écritures d'une clé : avec ou sans 0x, en minuscules ou en majuscules."""
    nue = cle.removeprefix("0x")
    return {cle, nue, nue.upper(), "0x" + nue.upper()}


def test_creer_range_la_cle_hors_du_depot(tmp_path, monkeypatch, capsys):
    maison = tmp_path / "Dossier de l'élève"
    monkeypatch.setenv("HOME", str(maison))
    monkeypatch.setenv("USERPROFILE", str(maison))

    assert cli.main(["portefeuille", "creer", "acheteur"]) == 0

    chemin = maison / ".agentic-paiements" / "portefeuilles" / "acheteur.cle"
    assert portefeuilles.fichier("acheteur") == chemin
    assert not chemin.resolve().is_relative_to(RACINE.resolve())
    cle = la_cle("acheteur")
    assert re.fullmatch(r"0x[0-9a-f]{64}", cle)
    if os.name == "posix":  # sous Windows, les droits ne se règlent pas ainsi
        assert stat.S_IMODE(chemin.stat().st_mode) == 0o600
        assert stat.S_IMODE(chemin.parent.stat().st_mode) == 0o700
    adresse = Account.from_key(cle).address
    sortie = capsys.readouterr().out
    assert f"Portefeuille acheteur créé. Son adresse : {adresse}" in sortie
    assert not any(forme in sortie for forme in formes(cle))
    assert all(cle not in valeur for valeur in os.environ.values())


def test_deux_portefeuilles_differents():
    assert portefeuilles.creer("acheteur") != portefeuilles.creer("vendeur")
    assert la_cle("acheteur") != la_cle("vendeur")


def test_creer_n_ecrase_jamais(capsys):
    adresse = portefeuilles.creer("vendeur")
    avant = portefeuilles.fichier("vendeur").read_bytes()

    assert cli.main(["portefeuille", "creer", "vendeur"]) == 1

    sortie = capsys.readouterr().out
    assert f"Le portefeuille vendeur existe déjà, à l'adresse {adresse} ; le kit ne l'écrase jamais." in sortie
    assert portefeuilles.fichier("vendeur").read_bytes() == avant


def test_creer_refuse_un_dossier_personnel_dans_le_depot(monkeypatch):
    monkeypatch.setenv("HOME", str(RACINE))
    monkeypatch.setenv("USERPROFILE", str(RACINE))
    with pytest.raises(portefeuilles.PortefeuilleRefuse, match="serait dans le dépôt"):
        portefeuilles.creer("acheteur")
    assert not (RACINE / ".agentic-paiements").exists()


@pytest.mark.parametrize("appel", [
    ["portefeuille", "creer", "banque"],
    ["portefeuille", "adresse", "../acheteur"],
])
def test_role_inconnu(appel, capsys):
    assert cli.main(appel) == 1
    assert "n'existe pas ; le kit en connaît deux : acheteur et vendeur." in capsys.readouterr().out
    assert not portefeuilles.dossier().exists() or not any(portefeuilles.dossier().iterdir())


@pytest.mark.parametrize("appel", [
    ["portefeuille"], ["portefeuille", "creer"], ["portefeuille", "doter", "acheteur"],
    ["portefeuille", "importer", "acheteur", "0x" + "1" * 64],
])
def test_usage(appel, capsys):
    # Aucune commande n'importe une clé existante (SPEC § 5.1).
    assert cli.main(appel) == 1
    assert capsys.readouterr().out.startswith("Usage : uv run kit portefeuille creer|adresse|solde <rôle>")
    assert not portefeuilles.existe("acheteur")


def test_portefeuille_absent(capsys):
    assert cli.main(["portefeuille", "adresse", "acheteur"]) == 1
    assert capsys.readouterr().out.strip() == (
        "Le portefeuille acheteur n'existe pas encore. Crée-le : uv run kit portefeuille creer acheteur"
    )


def test_adresse_doter_solde(capsys):
    adresse = portefeuilles.creer("acheteur")
    capsys.readouterr()

    assert cli.main(["portefeuille", "adresse", "acheteur"]) == 0
    assert capsys.readouterr().out == adresse + "\n"
    assert cli.main(["portefeuille", "solde", "acheteur"]) == 0
    assert capsys.readouterr().out == "acheteur : 0 LOCAL sur le réseau local\n"
    assert cli.main(["portefeuille", "doter", "acheteur", "5", "--reseau", "local"]) == 0
    assert capsys.readouterr().out == "acheteur doté de 5 LOCAL sur le réseau local. Solde : 5 LOCAL\n"
    assert cli.main(["portefeuille", "doter", "acheteur", "0.25"]) == 0
    assert cli.main(["portefeuille", "solde", "acheteur", "--reseau=local"]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == "acheteur : 5.25 LOCAL sur le réseau local"

    # Le registre est celui du test, jamais celui de la machine ; il se lit à l'œil.
    assert registre.fichier().parent != RACINE / "local"
    assert registre.lire(LOCAL)["soldes"] == {adresse.lower(): "5.25"}
    # Le supprimer remet le réseau local à zéro.
    registre.fichier().unlink()
    assert portefeuilles.solde("acheteur", LOCAL) == "0"


@pytest.mark.parametrize("montant", ["abc", "-1", "0", "0.0000001", "nan", "inf", "5,00"])
def test_montant_refuse(montant, capsys):
    portefeuilles.creer("acheteur")
    assert cli.main(["portefeuille", "doter", "acheteur", montant]) == 1
    assert "Montant refusé" in capsys.readouterr().out
    assert portefeuilles.solde("acheteur", LOCAL) == "0"


def test_doter_en_meme_temps():
    # Deux commandes qui écrivent au registre au même moment : aucune n'écrase l'autre.
    portefeuilles.creer("acheteur")
    portefeuilles.creer("vendeur")
    fils = [threading.Thread(target=portefeuilles.doter, args=(role, "1", LOCAL)) for role in ("acheteur", "vendeur") * 5]
    for fil in fils:
        fil.start()
    for fil in fils:
        fil.join()
    assert portefeuilles.solde("acheteur", LOCAL) == portefeuilles.solde("vendeur", LOCAL) == "5"


def test_registre_illisible(capsys):
    portefeuilles.creer("acheteur")
    registre.fichier().parent.mkdir(parents=True)
    registre.fichier().write_text("{pas du json", encoding="utf-8")
    assert cli.main(["portefeuille", "solde", "acheteur"]) == 1
    assert "ne se lit pas. Supprime-le pour repartir de zéro" in capsys.readouterr().out


def test_cle_jamais_affichee(portefeuilles_dotes, capsys):
    for role in portefeuilles.ROLES:
        for appel in (["creer", role], ["adresse", role], ["solde", role], ["doter", role, "1"]):
            cli.main(["portefeuille", *appel])
    assert cli.main(["controle", "--hors-ligne"]) == 0
    sortie = capsys.readouterr()
    for role in portefeuilles.ROLES:
        assert not any(forme in sortie.out + sortie.err for forme in formes(la_cle(role)))


def test_trace_sans_cle_de_portefeuille(portefeuilles_dotes):
    cle = la_cle("acheteur")
    for forme in formes(cle):
        assert traces.anonymiser(f"clé : {forme}.") == "clé : <clé>."


def test_controle_sans_portefeuille(capsys):
    # Contre-épreuve de SPEC § 9 : sans portefeuille, controle finit par ÉCHEC et nomme la cause.
    assert cli.main(["controle", "--hors-ligne"]) == 1
    sortie = capsys.readouterr().out
    assert "ÉCHEC  portefeuilles : acheteur et vendeur absents de cette machine." in sortie
    assert "Que faire : lance uv run kit portefeuille creer acheteur puis uv run kit portefeuille creer vendeur." in sortie
    assert sortie.strip().splitlines()[-1] == "ÉCHEC"

    portefeuilles.creer("acheteur")
    assert controle.verifier_portefeuilles()[1] == "portefeuilles : vendeur absent de cette machine."


def test_controle_cle_de_portefeuille_dans_le_depot(tmp_path, monkeypatch, portefeuilles_dotes):
    if shutil.which("git") is None:
        pytest.skip("git absent de cette machine")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    copie = copier_kit(tmp_path / "copie")
    subprocess.run(["git", "init", "-q"], cwd=copie, check=True)
    assert controle.verifier_secrets(copie)[0]
    # Une clé de portefeuille n'a pas de forme reconnaissable : seule la comparaison exacte la trouve.
    (copie / "equipe" / "brouillon.py").write_text(f'CLE = "{la_cle("vendeur").upper()}"\n', encoding="utf-8")

    bon, texte, _ = controle.verifier_secrets(copie)

    assert not bon
    assert texte == "secret dans le dépôt : equipe/brouillon.py contient la clé d'un portefeuille de cette machine."


# --- La liste fermée des réseaux (SPEC § 5.2) ----------------------------------------


def test_liste_fermee():
    assert list(reseaux.RESEAUX) == ["local"]
    assert reseaux.choisir("local") is LOCAL
    # Un identifiant qu'aucun réseau public ne porte, un jeton à six décimales comme l'USDC.
    assert LOCAL.identifiant == "eip155:402402" and LOCAL.decimales == 6
    with pytest.raises(reseaux.ReseauRefuse, match="ne connaît que local"):
        reseaux.choisir("base-sepolia")


@pytest.mark.parametrize("appel", [
    ["portefeuille", "solde", "acheteur", "--reseau", "base-sepolia"],
    ["portefeuille", "doter", "acheteur", "5", "--reseau", "sepolia"],
    ["controle", "--hors-ligne", "--reseau", "reseau-invente"],
    ["facilitator", "--reseau", "base-sepolia"],
])
def test_reseau_hors_liste_refuse(appel, portefeuilles_dotes, capsys):
    # Contre-épreuve de SPEC § 9 : un réseau hors liste est refusé.
    assert cli.main(appel) == 1
    nom = appel[appel.index("--reseau") + 1]
    assert capsys.readouterr().out.strip() == (
        f"Réseau refusé : le réseau {nom!r} n'est pas dans la liste du kit, qui ne connaît que local. "
        "Relance la commande avec --reseau local."
    )
    assert portefeuilles.solde("acheteur", LOCAL) == "5"


def test_option_reseau_sans_valeur(capsys):
    assert cli.main(["portefeuille", "solde", "acheteur", "--reseau"]) == 1
    assert capsys.readouterr().out.strip() == "L'option --reseau attend une valeur, par exemple : --reseau local."


def test_reglages_hors_liste(tmp_path, portefeuilles_dotes, capsys):
    copie = copier_kit(tmp_path / "copie")
    reglages_toml = copie / "equipe" / "reglages.toml"
    reglages_toml.write_text(reglages_toml.read_text(encoding="utf-8").replace('reseau = "local"', 'reseau = "invente"'),
                             encoding="utf-8")
    assert controle.controler(copie, hors_ligne=True) == 1
    sortie = capsys.readouterr().out
    assert "ÉCHEC  réseau : hors de la liste du kit, ou réglages illisibles." in sortie
    assert "equipe/reglages.toml choisit le réseau 'invente', qui n'est pas dans la liste du kit (local)." in sortie
