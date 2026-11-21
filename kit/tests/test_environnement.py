"""Environnement : ce qui change d'une machine à l'autre, et les règles du dépôt qu'une machine vérifie."""

import ast
import os
import re
import shutil
import socket
import subprocess
import tomllib

import pytest

from kit import RACINE

from conftest import copier_kit, lancer_kit

# Ce qui n'est pas publié avec le dépôt : on ne le parcourt pas.
HORS_DU_DEPOT = {".git", ".venv", "__pycache__", ".pytest_cache"}


def fichiers_publies():
    """Les fichiers du dépôt, hors de ce que git ignore d'office et des caches."""
    for fichier in RACINE.rglob("*"):
        if HORS_DU_DEPOT & set(fichier.relative_to(RACINE).parts) or not fichier.is_file():
            continue
        yield fichier


# --- Les quatre pièges d'environnement (SPEC § 5.6) ------------------------------


def test_chemin_avec_espaces_et_accents(tmp_path):
    dossier = copier_kit(tmp_path / "Dossier de l'élève" / "kit à tester")
    for commande in (["installer"], ["controle", "--hors-ligne"]):
        code, sortie = lancer_kit(dossier, *commande)
        assert code == 0, sortie
    assert sortie.strip().splitlines()[-1] == "RÉUSSITE"


def test_affichage_des_accents(tmp_path):
    # Une console réglée sur un encodage sans accents, comme certaines sous Windows.
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "ascii"
    env.pop("PYTHONUTF8", None)
    code, sortie = lancer_kit(RACINE, env=env)
    assert code == 0
    assert "vérifie l'installation" in sortie


def test_fins_de_ligne(tmp_path):
    # .gitattributes range tout fichier texte en LF ; un poste Windows peut
    # pourtant en extraire une copie en CRLF : le kit la lit de la même façon.
    regles = (RACINE / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "* text=auto eol=lf" in regles
    dossier = copier_kit(tmp_path / "crlf")
    equipe = dossier / "equipe.toml"
    equipe.write_bytes(equipe.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    code, sortie = lancer_kit(dossier, "controle", "--hors-ligne")
    assert code == 0, sortie
    assert "équipe : accueil" in sortie


def test_dossier_sans_git(tmp_path):
    dossier = copier_kit(tmp_path / "archive")
    env = os.environ.copy()
    env["GIT_CEILING_DIRECTORIES"] = str(tmp_path)  # git ne cherche pas de dépôt plus haut
    assert not (dossier / ".git").exists()
    if shutil.which("git"):
        hors_depot = subprocess.run(["git", "rev-parse", "--git-dir"], cwd=dossier, env=env, capture_output=True)
        assert hors_depot.returncode != 0
    for commande in (["installer"], ["controle", "--hors-ligne"]):
        code, sortie = lancer_kit(dossier, *commande, env=env)
        assert code == 0, sortie
    assert "pas de dépôt git ici" in sortie


# --- Le dépôt ---------------------------------------------------------------------


def test_gitignore():
    motifs = (RACINE / ".gitignore").read_text(encoding="utf-8").splitlines()
    for motif in (".venv/", "__pycache__/", ".pytest_cache/", ".DS_Store", ".env", "local/"):
        assert motif in motifs


def test_equipe_livre_vide():
    # equipe/ appartient aux équipes : le kit le livre vide, avec de quoi exister dans git.
    assert sorted(f.name for f in (RACINE / "equipe").iterdir() if f.name != "__pycache__") == [".gitkeep"]


def test_dependances_figees():
    projet = tomllib.loads((RACINE / "pyproject.toml").read_text(encoding="utf-8"))
    assert projet["project"]["dependencies"] == []
    assert projet["dependency-groups"] == {"dev": ["pytest"]}
    verrou = tomllib.loads((RACINE / "uv.lock").read_text(encoding="utf-8"))
    (kit,) = [paquet for paquet in verrou["package"] if paquet["name"] == projet["project"]["name"]]
    assert kit.get("dependencies", []) == []
    assert [d["name"] for d in kit["dev-dependencies"]["dev"]] == ["pytest"]
    # Aucune dépendance ne se compile : chaque paquet du verrouillage a une roue
    # pour toutes les plateformes (SPEC § 2).
    for paquet in verrou["package"]:
        if paquet is not kit:
            assert any(roue["url"].endswith("-none-any.whl") for roue in paquet["wheels"]), paquet["name"]
    assert (RACINE / ".python-version").read_text(encoding="utf-8").strip() == "3.12"


def test_fichiers_texte_ouverts_en_utf8():
    for fichier in (RACINE / "kit").rglob("*.py"):
        for noeud in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
            if not isinstance(noeud, ast.Call):
                continue
            nom = getattr(noeud.func, "attr", getattr(noeud.func, "id", None))
            if getattr(getattr(noeud.func, "value", None), "id", None) == "os":
                continue  # os.open rend un descripteur, sans encodage ; c'est open() qui le lit ou l'écrit
            mode = [a.value for a in noeud.args[1:2] if isinstance(a, ast.Constant)]
            if nom in ("open", "read_text", "write_text") and not any("b" in m for m in mode):
                cles = {mot.arg for mot in noeud.keywords}
                assert "encoding" in cles, f"{fichier.name}, ligne {noeud.lineno} : encoding manquant"


def test_aucun_script_shell():
    for fichier in fichiers_publies():
        assert fichier.suffix not in (".sh", ".bat", ".cmd", ".ps1"), fichier


# --- Les règles de CLAUDE.md qu'une machine vérifie ---------------------------------


def test_aucune_adresse_electronique():
    # Règle 3 : aucune donnée personnelle.
    adresse = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
    for fichier in fichiers_publies():
        texte = fichier.read_bytes().decode("utf-8", errors="ignore")
        assert not adresse.search(texte), fichier


def test_aucun_identifiant_de_reseau_principal():
    # Règle 5 : réseaux de test seulement. Les identifiants interdits sont
    # écrits par morceaux, pour que ce fichier ne les contienne pas lui-même.
    # Ceux de Base et d'Ethereum, au format CAIP-2, et le nom court de Base.
    interdits = re.compile(
        r"\beip155:(?:8453|1)\b|[\"']base[\"']|\bbase-main" + "net\\b|\\bethereum-main" + "net\\b",
        flags=re.IGNORECASE,
    )
    for fichier in fichiers_publies():
        if fichier.name == "uv.lock":
            continue  # des empreintes de paquets, aucun réglage de réseau
        texte = fichier.read_bytes().decode("utf-8", errors="ignore")
        trouve = interdits.search(texte)
        assert not trouve, f"{fichier.relative_to(RACINE)} : {trouve.group() if trouve else ''}"


def test_garde_reseau():
    # Règle 7 : les tests ne touchent pas au réseau. Le garde-réseau de
    # conftest.py refuse une adresse hors de la machine avant toute connexion.
    with socket.socket() as prise:
        with pytest.raises(RuntimeError, match="connexion hors de la machine"):
            prise.connect(("192.0.2.1", 443))  # une adresse réservée à la documentation
    # Une connexion à la machine elle-même reste permise.
    with socket.socket() as serveur, socket.socket() as client:
        serveur.bind(("127.0.0.1", 0))
        serveur.listen(1)
        client.connect(serveur.getsockname())
