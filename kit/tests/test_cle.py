"""La clé du modèle : rangée hors du dépôt, jamais affichée, jamais exigée par le lot 0.

Aucun test ne lit la vraie clé : conftest.py donne à chacun un faux dossier
personnel, vide, et retire la variable AGENTIC_PAIEMENTS_CLE.
"""

import os
import shutil
import stat
import subprocess

import pytest

from kit import RACINE, cle, cli, controle

from conftest import FAUSSE_CLE, copier_kit

# Une autre fausse clé, construite par morceaux elle aussi.
VARIABLE_CLE = "sk-" + "ant-variable-" + "0" * 24


def test_cle_hors_du_depot(tmp_path, monkeypatch):
    maison = tmp_path / "Dossier de l'élève"
    monkeypatch.setenv("HOME", str(maison))
    monkeypatch.setenv("USERPROFILE", str(maison))

    chemin = cle.enregistrer(f"  {FAUSSE_CLE}\n")

    assert chemin == maison / ".agentic-paiements" / "cle"
    assert not chemin.resolve().is_relative_to(RACINE.resolve())
    assert chemin.read_text(encoding="utf-8") == FAUSSE_CLE + "\n"
    if os.name == "posix":  # sous Windows, les droits ne se règlent pas ainsi
        assert stat.S_IMODE(chemin.stat().st_mode) == 0o600
    for fichier in RACINE.rglob("*"):
        caches = {".git", ".venv", "__pycache__", ".pytest_cache"}  # hors du dépôt publié
        if caches & set(fichier.relative_to(RACINE).parts) or not fichier.is_file():
            continue
        assert FAUSSE_CLE.encode() not in fichier.read_bytes(), fichier

    # Un dossier personnel qui serait le dépôt lui-même : refusé, et rien n'est écrit.
    monkeypatch.setenv("HOME", str(RACINE))
    monkeypatch.setenv("USERPROFILE", str(RACINE))
    with pytest.raises(cle.CleRefusee, match="serait dans le dépôt"):
        cle.enregistrer(FAUSSE_CLE)
    assert not (RACINE / ".agentic-paiements").exists()


def test_fichier_puis_variable(monkeypatch):
    assert cle.trouver() == (None, None)
    monkeypatch.setenv(cle.VARIABLE, f" {VARIABLE_CLE} ")
    assert cle.trouver() == (VARIABLE_CLE, f"variable {cle.VARIABLE}")
    cle.enregistrer(FAUSSE_CLE)
    assert cle.trouver() == (FAUSSE_CLE, "fichier du dossier personnel")  # uv run kit cle a le dernier mot


@pytest.mark.parametrize("texte", ["", "bonjour", "sk-" + "ant-court", f"{FAUSSE_CLE} {FAUSSE_CLE}", "hf_" + "x" * 30])
def test_cle_mal_formee_refusee(texte):
    with pytest.raises(cle.CleRefusee, match="forme d'une clé"):
        cle.enregistrer(texte)
    assert not cle.fichier().exists()


def test_kit_cle_dans_un_terminal(monkeypatch, capsys):
    monkeypatch.setattr(cle, "interactif", lambda: True)
    monkeypatch.setattr(cle.getpass, "getpass", lambda invite: FAUSSE_CLE)
    assert cli.main(["cle"]) == 0
    assert "Clé enregistrée" in capsys.readouterr().out
    assert cli.main(["cle"]) == 0
    sortie = capsys.readouterr().out
    assert "Clé remplacée" in sortie and "Étape suivante : uv run kit controle" in sortie
    assert FAUSSE_CLE not in sortie and FAUSSE_CLE[:12] not in sortie
    assert cle.lire() == FAUSSE_CLE
    assert all(FAUSSE_CLE not in valeur for valeur in os.environ.values())  # jamais dans l'environnement


def test_kit_cle_sans_terminal(monkeypatch, capsys):
    assert cli.main(["cle"]) == 1
    assert f"la variable {cle.VARIABLE} est vide" in capsys.readouterr().out
    monkeypatch.setenv(cle.VARIABLE, FAUSSE_CLE)
    assert cli.main(["cle"]) == 0
    assert FAUSSE_CLE not in capsys.readouterr().out
    assert cle.fichier().read_text(encoding="utf-8").strip() == FAUSSE_CLE


def test_kit_cle_refusee(monkeypatch, capsys):
    monkeypatch.setattr(cle, "interactif", lambda: True)
    monkeypatch.setattr(cle.getpass, "getpass", lambda invite: "pas une clé")
    assert cli.main(["cle"]) == 1
    assert "Clé refusée : ce texte n'a pas la forme d'une clé du modèle" in capsys.readouterr().out
    assert not cle.fichier().exists()


def test_installer_ne_demande_rien(monkeypatch, capsys):
    # Même dans un terminal où l'on pourrait taper : installer ne demande rien (SPEC § 4).
    monkeypatch.setattr(cle, "interactif", lambda: True)
    monkeypatch.setattr(cle.getpass, "getpass", lambda invite: pytest.fail("installer a demandé une clé"))
    monkeypatch.setattr("builtins.input", lambda *_: pytest.fail("installer a demandé une saisie"))
    assert cli.main(["installer"]) == 0
    assert cli.main(["installer"]) == 0  # se relance sans risque
    assert "Installation terminée" in capsys.readouterr().out
    assert not cle.fichier().exists()


def test_controle_sans_cle_reussit(portefeuilles_dotes, capsys):
    # Aucune commande du lot 0 n'exige la clé du modèle (SPEC § 4).
    assert cle.lire() is None
    assert controle.controler(RACINE, hors_ligne=True) == 0
    assert controle.controler(RACINE) == 0
    assert capsys.readouterr().out.strip().splitlines()[-1] == "RÉUSSITE"


def test_controle_cle_dans_un_fichier_du_depot(tmp_path, monkeypatch, capsys):
    if shutil.which("git") is None:
        pytest.skip("git absent de cette machine")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    copie = copier_kit(tmp_path / "copie")
    subprocess.run(["git", "init", "-q"], cwd=copie, check=True)
    subprocess.run(["git", "add", "kit", "equipe.toml"], cwd=copie, check=True)
    assert controle.verifier_secrets(copie)[0]
    # Un fichier pas encore suivi, qu'un « git add . » ajouterait.
    (copie / "notes.txt").write_text(f"ma clé : {FAUSSE_CLE}\n", encoding="utf-8")

    assert controle.controler(copie, hors_ligne=True) == 1
    sortie = capsys.readouterr().out
    assert "ÉCHEC  secret dans le dépôt : notes.txt contient ce qui ressemble à une clé du modèle." in sortie
    assert FAUSSE_CLE not in sortie


def test_controle_cle_en_usage_de_forme_inattendue(tmp_path, monkeypatch, capsys):
    """La clé enregistrée sur la machine se cherche telle quelle, même sans la forme d'une clé."""
    if shutil.which("git") is None:
        pytest.skip("git absent de cette machine")
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    etrange = "clef-" + "maison-" + "9" * 16
    monkeypatch.setenv(cle.VARIABLE, etrange)
    copie = copier_kit(tmp_path / "copie")
    subprocess.run(["git", "init", "-q"], cwd=copie, check=True)
    (copie / "brouillon.py").write_text(f'CLE = "{etrange}"\n', encoding="utf-8")

    bon, texte, _ = controle.verifier_secrets(copie)

    assert not bon and "brouillon.py" in texte
    assert etrange not in texte


def test_controle_hors_d_un_depot_git(tmp_path, monkeypatch):
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    bon, texte, _ = controle.verifier_secrets(copier_kit(tmp_path / "archive"))
    assert bon and "pas de dépôt git ici" in texte
