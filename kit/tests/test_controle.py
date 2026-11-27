"""Contrôle et ligne de commande : RÉUSSITE sur le dépôt tel quel, ÉCHEC nommé dès qu'un point casse."""

import pytest

from kit import cli, controle

from conftest import copier_kit, lancer_kit


@pytest.fixture
def copie(tmp_path):
    return copier_kit(tmp_path / "copie")


def derniere_ligne(texte):
    return texte.strip().splitlines()[-1]


def test_controle_hors_ligne_reussit(portefeuilles_dotes, capsys):
    assert cli.main(["controle", "--hors-ligne"]) == 0
    sortie = capsys.readouterr().out
    assert derniere_ligne(sortie) == "RÉUSSITE"
    for point in (
        "équipe : accueil", "traces : dossier traces/ inscriptible", "secret dans le dépôt : ",
        f"portefeuilles : acheteur {portefeuilles_dotes['acheteur']}, vendeur {portefeuilles_dotes['vendeur']}",
        "réseau : local, dans la liste du kit (eip155:402402)",
    ):
        assert point in sortie


@pytest.mark.parametrize("equipe", ["accueil", "equipe-1", "equipe-9", "equipe-10", "equipe-19"])
def test_equipe_valide(tmp_path, equipe):
    (tmp_path / "equipe.toml").write_text(f'equipe = "{equipe}"\n', encoding="utf-8")
    assert controle.verifier_equipe(tmp_path)[0]


@pytest.mark.parametrize("contenu", [
    'equipe = "equipe-0"', 'equipe = "equipe-20"', 'equipe = "equipe-01"', 'equipe = "Equipe-1"',
    'equipe = "les-meilleurs"', 'equipe = ""', "equipe = 3", 'nom = "accueil"', "equipe = ",
])
def test_equipe_non_valide(tmp_path, contenu):
    (tmp_path / "equipe.toml").write_text(contenu + "\n", encoding="utf-8")
    bon, texte, que_faire = controle.verifier_equipe(tmp_path)
    assert not bon
    assert texte.startswith("équipe :") and "equipe.toml" in que_faire and "1 à 19" in que_faire


def test_equipe_absente(tmp_path):
    bon, texte, _ = controle.verifier_equipe(tmp_path)
    assert not bon and "equipe.toml est absent" in texte


def test_equipe_non_valide_fait_echouer(copie):
    (copie / "equipe.toml").write_text('equipe = "prenom-nom"\n', encoding="utf-8")
    code, sortie = lancer_kit(copie, "controle", "--hors-ligne")
    assert code == 1
    assert "ÉCHEC  équipe : identifiant 'prenom-nom' non valide." in sortie
    assert derniere_ligne(sortie) == "ÉCHEC"


def test_installer_reussit(capsys):
    assert cli.main(["installer"]) == 0
    sortie = capsys.readouterr().out
    assert "OK     Python 3.12." in sortie
    assert "Étape suivante : uv run kit portefeuille creer acheteur" in sortie


def test_aide_et_codes_de_sortie(capsys):
    assert cli.main([]) == 0
    aide = capsys.readouterr().out
    assert all(verbe in aide for verbe in ("installer", "controle", "--hors-ligne", "cle", "pousser"))
    assert cli.main(["inconnu"]) == 1
    assert cli.main(["controle", "--inconnue"]) == 1
    assert cli.main(["controle", "en-trop"]) == 1


def test_erreur_inattendue_sans_trace_python(monkeypatch, capsys):
    def panne(**_):
        raise RuntimeError("panne simulée")

    monkeypatch.setattr(controle, "controler", panne)
    assert cli.main(["controle"]) == 1
    sortie = capsys.readouterr()
    assert "Erreur inattendue : panne simulée" in sortie.out
    assert "Traceback" not in sortie.out + sortie.err

    assert cli.main(["controle", "--detail"]) == 1
    assert "Traceback" in capsys.readouterr().err


def test_traces_non_inscriptibles(copie, capsys):
    # Un fichier à la place du dossier : le cas se reproduit sur les trois systèmes.
    (copie / "traces").write_text("pas un dossier", encoding="utf-8")
    assert controle.controler(copie, hors_ligne=True) == 1
    sortie = capsys.readouterr().out
    assert "traces : le kit ne peut pas écrire dans le dossier traces/." in sortie
    assert "Que faire : vérifie que traces/ est un dossier" in sortie
    assert derniere_ligne(sortie) == "ÉCHEC"


def test_controle_ne_laisse_aucun_fichier(copie, portefeuilles_dotes, capsys):
    assert controle.controler(copie, hors_ligne=True) == 0
    assert "traces : dossier traces/ inscriptible" in capsys.readouterr().out
    assert list((copie / "traces").iterdir()) == []
