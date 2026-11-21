"""Traces : écrites même en cas d'erreur, anonymes, sans collision de noms, liste de champs fermée.

Chaque test écrit dans un dépôt minimal, sous un dossier temporaire, jamais
dans traces/ du kit. Une sorte de trace inventée pour les tests, EXEMPLE, tient
lieu des sortes que la spec décrit.
"""

import getpass
import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from fractions import Fraction

import pytest

from kit import RACINE, traces

from conftest import FAUSSE_CLE, VRAI_DOSSIER_PERSONNEL

# Les champs que toute trace porte, d'après SPEC § 7.1, recopiés ici : un
# champ ajouté dans le code sans passer par la spec fait échouer test_champs_communs.
EN_TETE_DE_LA_SPEC = ("format", "horodatage", "equipe", "etat", "commit")
EN_FIN_DE_LA_SPEC = ("duree_s", "erreur")

# Une sorte inventée pour les tests : deux champs propres.
EXEMPLE = traces.Sorte("exemples", 1, ("commande", "resultat"))
CHAMPS_EXEMPLE = EN_TETE_DE_LA_SPEC + ("commande", "resultat") + EN_FIN_DE_LA_SPEC

# Un dossier personnel et un nom d'utilisateur inventés, à la façon de Windows.
DOSSIER_FICTIF = "C:\\Users\\Élève Témoin"
UTILISATEUR_FICTIF = "eltemoin"


@pytest.fixture
def racine(tmp_path, monkeypatch):
    """Un dépôt minimal, hors de tout dépôt git : equipe.toml et equipe/."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    racine = tmp_path / "depot"
    equipe = racine / "equipe"
    equipe.mkdir(parents=True)
    (racine / "equipe.toml").write_text('equipe = "equipe-3"\n', encoding="utf-8")
    (equipe / "vendeur.py").write_text("# Le service de l'équipe.\n", encoding="utf-8")
    (equipe / "reglages.toml").write_text('prix = "0.01"\n', encoding="utf-8")
    return racine


def executer(racine, commande="exemple"):
    """Une exécution tracée, qui réussit."""
    with traces.tracer(EXEMPLE, racine, commande=commande) as trace:
        trace.noter(resultat={"statut": "fini", "valeur": 12})


def fichiers_de_traces(racine):
    return sorted((racine / "traces" / "exemples").rglob("*.json"))


def lire_unique(racine):
    """La seule trace écrite : JSON valide, avec exactement les champs de la liste, dans l'ordre."""
    (chemin,) = fichiers_de_traces(racine)
    trace = json.loads(chemin.read_text(encoding="utf-8"))
    assert tuple(trace) == CHAMPS_EXEMPLE
    return trace


def test_champs_communs():
    assert traces.CHAMPS_DE_TETE == EN_TETE_DE_LA_SPEC
    assert traces.CHAMPS_DE_FIN == EN_FIN_DE_LA_SPEC
    assert EXEMPLE.champs == CHAMPS_EXEMPLE


def test_trace_d_une_execution(racine):
    executer(racine)
    trace = lire_unique(racine)
    assert trace["format"] == EXEMPLE.format
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", trace["horodatage"])
    assert trace["equipe"] == "equipe-3"
    assert re.fullmatch(r"[0-9a-f]{16}", trace["etat"])
    assert trace["commande"] == "exemple" and trace["resultat"] == {"statut": "fini", "valeur": 12}
    assert trace["erreur"] is None and trace["duree_s"] >= 0
    (chemin,) = fichiers_de_traces(racine)
    assert chemin.parent.name == trace["horodatage"][:10]


def test_deux_traces_meme_seconde(racine, monkeypatch):
    instant = datetime(2026, 12, 14, 9, 35, 12, tzinfo=timezone.utc)
    monkeypatch.setattr(traces, "maintenant", lambda: instant)
    executer(racine)
    executer(racine)
    # Le pire cas : le deuxième tirage du suffixe retombe sur un nom déjà pris.
    tirages = iter(["0000aaaa", "0000aaaa", "0000bbbb"])
    monkeypatch.setattr(traces.secrets, "token_hex", lambda _: next(tirages))
    traces.ecrire_trace(EXEMPLE, {"commande": "première"}, racine, instant)
    traces.ecrire_trace(EXEMPLE, {"commande": "deuxième"}, racine, instant)

    chemins = fichiers_de_traces(racine)
    assert len(chemins) == 4
    assert {chemin.parent.name for chemin in chemins} == {"2026-12-14"}
    assert all(chemin.name.startswith("20261214T093512Z-") for chemin in chemins)
    premiere = racine / "traces" / "exemples" / "2026-12-14" / "20261214T093512Z-0000aaaa.json"
    assert json.loads(premiere.read_text(encoding="utf-8"))["commande"] == "première"


def test_champ_hors_liste_refuse(racine):
    with pytest.raises(ValueError, match="hors liste : utilisateur"):
        traces.ecrire_trace(EXEMPLE, {"commande": "q", "utilisateur": "x"}, racine)
    assert fichiers_de_traces(racine) == []

    # Pendant une exécution, le champ est refusé tout de suite et la trace s'écrit sans lui.
    with pytest.raises(ValueError, match="hors liste : machine"):
        with traces.tracer(EXEMPLE, racine, commande="q") as trace:
            trace.noter(machine="x")
    trace = lire_unique(racine)
    assert "hors liste : machine" in trace["erreur"]


def test_trace_anonyme(racine, monkeypatch):
    monkeypatch.setattr(traces, "dossier_personnel", lambda: DOSSIER_FICTIF)
    monkeypatch.setattr(traces, "nom_utilisateur", lambda: UTILISATEUR_FICTIF)
    oblique = DOSSIER_FICTIF.replace("\\", "/")
    (racine / "equipe" / "acheteur.py").write_text(
        f'DOSSIER = r"{DOSSIER_FICTIF}\\kit"\nCLE = "{FAUSSE_CLE}"\n', encoding="utf-8"
    )
    commande = f"Ici {UTILISATEUR_FICTIF}, avec la clé {FAUSSE_CLE}, dans {DOSSIER_FICTIF}\\kit"
    with pytest.raises(FileNotFoundError):
        with traces.tracer(EXEMPLE, racine, commande=commande) as trace:
            trace.noter(resultat={
                "lu": f'open("{oblique}/kit/a.json")',
                "vu": f"{UTILISATEUR_FICTIF.upper()} a lu {DOSSIER_FICTIF!r}",
            })
            raise FileNotFoundError(f"{DOSSIER_FICTIF}\\kit\\a.json")

    (chemin,) = fichiers_de_traces(racine)
    texte = chemin.read_text(encoding="utf-8")
    # Trois absences : le dossier personnel, le nom d'utilisateur, la clé.
    for forme in (DOSSIER_FICTIF, oblique, DOSSIER_FICTIF.replace("\\", "\\\\"), "Témoin"):
        assert forme not in texte
    assert UTILISATEUR_FICTIF not in texte.lower()
    assert FAUSSE_CLE not in texte and "sk-" + "ant" not in texte
    # Ce qui est remplacé est marqué, pas supprimé.
    trace = lire_unique(racine)
    assert trace["commande"] == "Ici <utilisateur>, avec la clé <clé>, dans ~\\kit"
    assert trace["erreur"] == "FileNotFoundError : ~\\kit\\a.json"

    # La copie de l'état est anonymisée de la même façon.
    copie = racine / "traces" / "etats" / trace["etat"] / "acheteur.py"
    assert copie.read_text(encoding="utf-8") == 'DOSSIER = r"~\\kit"\nCLE = "<clé>"\n'


def test_anonymiser_sur_cette_machine(monkeypatch):
    # Le vrai dossier personnel de la machine, pas le faux de conftest.py.
    monkeypatch.setattr(traces, "dossier_personnel", lambda: str(VRAI_DOSSIER_PERSONNEL))
    dossier = VRAI_DOSSIER_PERSONNEL
    utilisateur = getpass.getuser()
    texte = traces.anonymiser(f"{dossier / 'kit'} {dossier.as_posix()}/kit {utilisateur}")
    assert str(dossier) not in texte and dossier.as_posix() not in texte
    assert not re.search(rf"(?<!\w){re.escape(utilisateur)}(?!\w)", texte, flags=re.IGNORECASE)


def test_anonymiser_mot_entier(monkeypatch):
    monkeypatch.setattr(traces, "dossier_personnel", lambda: "/home/temoin")
    monkeypatch.setattr(traces, "nom_utilisateur", lambda: "temoin")
    # Ni « temoins » ni le dossier d'un autre compte, /home/temoin2, ne sont touchés.
    assert traces.anonymiser("Temoin, temoins, /home/temoin/kit, /home/temoin2") == (
        "<utilisateur>, temoins, ~/kit, /home/temoin2"
    )


def test_trace_apres_exception(racine):
    with pytest.raises(RuntimeError):
        with traces.tracer(EXEMPLE, racine, commande="exemple") as trace:
            trace.noter(resultat={"statut": "en cours"})
            raise RuntimeError("panne simulée")
    trace = lire_unique(racine)
    assert trace["erreur"] == "RuntimeError : panne simulée"
    assert trace["resultat"] == {"statut": "en cours"}
    assert trace["duree_s"] >= 0


def test_trace_apres_interruption(racine):
    with pytest.raises(KeyboardInterrupt):
        with traces.tracer(EXEMPLE, racine, commande="exemple"):
            raise KeyboardInterrupt
    assert lire_unique(racine)["erreur"] == "interrompu"


def test_trace_quand_l_etat_ne_s_enregistre_pas(racine):
    # traces/etats/ est un fichier : l'état ne peut pas se copier, la trace s'écrit quand même.
    (racine / "traces").mkdir()
    (racine / "traces" / "etats").write_text("pas un dossier", encoding="utf-8")
    with pytest.raises(OSError):
        executer(racine)
    trace = lire_unique(racine)
    assert trace["etat"] is None and trace["erreur"]


def test_valeurs_hors_json(racine):
    resultat = {"entier": True, "fraction": Fraction(1, 2), "infini": float("inf"), "objet": object()}
    traces.ecrire_trace(EXEMPLE, {"resultat": resultat}, racine)
    trace = lire_unique(racine)["resultat"]
    assert trace["entier"] is True and trace["fraction"] == 0.5 and trace["infini"] == "inf"
    assert trace["objet"].startswith("<object object")


def test_etat_copie_une_fois(racine):
    equipe = racine / "equipe"
    (equipe / "acheteur.py").write_text("def payer(url):\n    return None\n", encoding="utf-8")
    (equipe / ".gitkeep").write_text("", encoding="utf-8")
    (equipe / "__pycache__").mkdir()
    (equipe / "__pycache__" / "acheteur.pyc").write_bytes(b"\x00\xff")
    (equipe / "notes.md").write_text("Hors de l'état.\n", encoding="utf-8")
    etats = racine / "traces" / "etats"

    premiere = traces.enregistrer_etat(racine)
    assert traces.enregistrer_etat(racine) == premiere
    copie = etats / premiere
    assert list(etats.iterdir()) == [copie]  # aucun dossier provisoire ne reste
    copies = sorted(f.relative_to(copie).as_posix() for f in copie.rglob("*") if f.is_file())
    assert copies == ["acheteur.py", "reglages.toml", "vendeur.py"]
    assert traces.empreinte_etat(traces.lire_etat(copie)) == premiere

    # Une empreinte déjà copiée n'est jamais recopiée.
    (copie / "vendeur.py").unlink()
    assert traces.enregistrer_etat(racine) == premiere
    assert not (copie / "vendeur.py").exists()

    # Un travail modifié donne un nouvel état, que la trace cite.
    (equipe / "reglages.toml").write_text('prix = "0.02"\n', encoding="utf-8")
    executer(racine)
    seconde = lire_unique(racine)["etat"]
    assert seconde != premiere
    assert sorted(dossier.name for dossier in etats.iterdir()) == sorted([premiere, seconde])


def test_etat_d_un_equipe_vide(tmp_path, monkeypatch):
    # Le dépôt livré : equipe/ ne contient que .gitkeep. L'état existe, vide.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    (tmp_path / "equipe").mkdir()
    (tmp_path / "equipe" / ".gitkeep").write_text("", encoding="utf-8")
    empreinte = traces.enregistrer_etat(tmp_path)
    assert empreinte == traces.empreinte_etat({})
    assert list((tmp_path / "traces" / "etats" / empreinte).iterdir()) == []


def test_etat_independant_des_fins_de_ligne(racine):
    vendeur = racine / "equipe" / "vendeur.py"
    avant = traces.empreinte_etat(traces.lire_etat(racine / "equipe"))
    # Sous Windows, le fichier de départ est peut-être déjà en CRLF : on repart de LF.
    en_lf = vendeur.read_bytes().replace(b"\r\n", b"\n")
    vendeur.write_bytes(en_lf.replace(b"\n", b"\r\n"))
    assert traces.empreinte_etat(traces.lire_etat(racine / "equipe")) == avant


def test_sans_git(racine, monkeypatch):
    assert traces.lire_commit(racine) is None  # un dossier qui n'est pas un dépôt
    monkeypatch.setenv("PATH", "")  # git introuvable
    assert traces.lire_commit(racine) is None
    executer(racine)
    trace = lire_unique(racine)
    assert trace["commit"] is None
    assert trace["erreur"] is None and trace["etat"]


def test_commit(racine):
    if shutil.which("git") is None:
        pytest.skip("git absent de cette machine")

    def git(*arguments):
        identite = ["-c", "user.name=kit", "-c", "user.email=kit", "-c", "commit.gpgsign=false"]
        subprocess.run(["git", *identite, *arguments], cwd=racine, check=True, capture_output=True)

    git("init", "-q")
    assert traces.lire_commit(racine) is None  # un dépôt sans commit
    git("add", "equipe.toml", "equipe")
    git("commit", "-q", "--no-verify", "-m", "état de départ")
    commit = traces.lire_commit(racine)
    assert re.fullmatch(r"[0-9a-f]{40,64}", commit)
    executer(racine)
    assert lire_unique(racine)["commit"] == commit


def test_equipe_non_valide_non_recopiee(racine):
    (racine / "equipe.toml").write_text('equipe = "prenom-nom"\n', encoding="utf-8")
    executer(racine)
    assert lire_unique(racine)["equipe"] is None


def test_aucun_motif_de_cle_dans_le_depot():
    for fichier in RACINE.rglob("*"):
        parties = set(fichier.relative_to(RACINE).parts)
        if parties & {".git", ".venv", "__pycache__", ".pytest_cache"} or not fichier.is_file():
            continue
        texte = fichier.read_bytes().decode("utf-8", errors="ignore")
        assert not traces.MOTIF_CLE.search(texte), fichier
