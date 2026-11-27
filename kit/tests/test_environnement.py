"""Environnement : ce qui change d'une machine à l'autre, et les règles du dépôt qu'une machine vérifie."""

import ast
import os
import re
import shutil
import socket
import subprocess
import sys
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


def test_chemin_avec_espaces_et_accents(tmp_path, portefeuilles_dotes):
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


def test_fins_de_ligne(tmp_path, portefeuilles_dotes):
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


def test_dossier_sans_git(tmp_path, portefeuilles_dotes):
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


# Ce que le kit livre dans equipe/ : le travail d'exemple que l'équipe reprend (SPEC § 6).
LIVRE_DANS_EQUIPE = ["acheteur.py", "reglages.toml", "vendeur.py"]


def test_equipe_livre():
    assert sorted(f.name for f in (RACINE / "equipe").iterdir() if f.name != "__pycache__") == LIVRE_DANS_EQUIPE


# Les dépendances d'exécution, et elles seules (CLAUDE.md, règle 6).
DEPENDANCES = ["x402[evm,httpx]==2.29.0", "fastapi>=0.162.0", "uvicorn>=0.54.0"]

# Les portables des étudiants. Sur chacun, tout paquet qu'il installe doit
# exister précompilé pour Python 3.12 : sans droits d'administrateur, pas de
# compilateur (SPEC § 2). La matrice ne prouve que trois de ces machines :
# celles de GitHub ont un processeur Apple sous macOS, Intel ailleurs.
PORTABLES = {
    "macOS, processeur Apple": ({"sys_platform": "darwin", "platform_machine": "arm64"}, r"macosx_\d+_\d+_(arm64|universal2)"),
    "macOS, processeur Intel": ({"sys_platform": "darwin", "platform_machine": "x86_64"}, r"macosx_\d+_\d+_(x86_64|universal2|intel)"),
    "Windows": ({"sys_platform": "win32", "platform_machine": "AMD64"}, r"win_amd64"),
    "Linux": ({"sys_platform": "linux", "platform_machine": "x86_64"}, r"manylinux[^-]*_x86_64"),
}


def lire_verrou():
    return tomllib.loads((RACINE / "uv.lock").read_text(encoding="utf-8"))["package"]


def test_dependances_figees():
    projet = tomllib.loads((RACINE / "pyproject.toml").read_text(encoding="utf-8"))
    assert projet["project"]["dependencies"] == DEPENDANCES
    assert projet["dependency-groups"] == {"dev": ["pytest"]}
    paquets = {paquet["name"]: paquet for paquet in lire_verrou()}
    kit = paquets[projet["project"]["name"]]
    assert sorted(d["name"] for d in kit["dependencies"]) == ["fastapi", "uvicorn", "x402"]
    assert [d["name"] for d in kit["dev-dependencies"]["dev"]] == ["pytest"]
    # La version de la bibliothèque du protocole ne monte que sur décision.
    assert paquets["x402"]["version"] == "2.29.0"
    assert (RACINE / ".python-version").read_text(encoding="utf-8").strip() == "3.12"


def test_aucune_dependance_a_compiler():
    from packaging.markers import Marker

    paquets = lire_verrou()
    # Qui demande chaque paquet, et à quelle condition : pywin32 n'est demandé que sous Windows.
    conditions = {}
    for paquet in paquets:
        listes = [paquet.get("dependencies", [])]
        listes += list(paquet.get("optional-dependencies", {}).values()) + list(paquet.get("dev-dependencies", {}).values())
        for liste in listes:
            for dependance in liste:
                conditions.setdefault(dependance["name"], []).append(dependance.get("marker"))
    for paquet in paquets:
        if paquet["name"] == "agentic-paiements-kit":
            continue
        roues = [roue["url"].rsplit("/", 1)[1] for roue in paquet.get("wheels", [])]
        if any(roue.endswith("-none-any.whl") for roue in roues):
            continue  # du Python seul : il va partout
        pour_312 = [roue for roue in roues if "-cp312-" in roue or "-abi3-" in roue]
        for portable, (machine, motif) in PORTABLES.items():
            env = {"python_version": "3.12", "python_full_version": "3.12.0", "implementation_name": "cpython",
                   "platform_python_implementation": "CPython", "extra": "", **machine}
            if not any(m is None or Marker(m).evaluate(env) for m in conditions.get(paquet["name"], [None])):
                continue  # ce portable ne l'installe pas
            assert any(re.search(motif, roue) for roue in pour_312), (
                f"{paquet['name']} {paquet['version']} n'a pas de version précompilée pour {portable}"
            )


def test_uv_refuse_de_compiler(tmp_path):
    """La garde de la matrice : avec UV_NO_BUILD, uv refuse de compiler, même là où un compilateur existe.

    Un paquet témoin, livré en sources seulement : pour l'installer, il
    faudrait le construire. uv refuse, sans rien télécharger. La matrice pose
    cette variable pour toute son exécution : l'installation du kit y échoue
    dès qu'une dépendance n'a pas de version précompilée pour le système.
    """
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("uv introuvable sur cette machine")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        assert os.environ.get("UV_NO_BUILD") == "1", "la matrice doit poser UV_NO_BUILD"
    temoin = tmp_path / "temoin"
    (temoin / "src" / "temoin_a_compiler").mkdir(parents=True)
    (temoin / "src" / "temoin_a_compiler" / "__init__.py").write_text("", encoding="utf-8")
    (temoin / "pyproject.toml").write_text(
        '[project]\nname = "temoin-a-compiler"\nversion = "0.0.1"\n\n'
        '[build-system]\nrequires = ["uv_build>=0.9,<0.14"]\nbuild-backend = "uv_build"\n',
        encoding="utf-8",
    )
    resultat = subprocess.run(
        [uv, "run", "--offline", "--no-project", "--isolated", "--python", sys.executable,
         "--with", str(temoin), "python", "-c", "pass"],
        cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120,
        env={**os.environ, "UV_NO_BUILD": "1"},
    )
    assert resultat.returncode != 0
    assert "Building source distributions is disabled" in resultat.stderr, resultat.stderr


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
