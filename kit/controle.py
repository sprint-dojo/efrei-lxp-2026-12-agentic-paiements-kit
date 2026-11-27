"""Vérifie l'installation point par point : `uv run kit controle`.

Chaque vérification rend une ligne (bon, texte, que_faire). Une ligne en
échec dit ce qui ne va pas, puis quoi faire. La dernière ligne affichée est
RÉUSSITE (code 0) ou ÉCHEC (code 1). Ce que le contrôle vérifie est la liste
de SPEC § 4.
"""

import re
import subprocess
import tempfile
import tomllib

from kit import RACINE, cle, portefeuilles, pousser, reglages, reseaux

# « accueil » avant la constitution des équipes, puis « equipe-1 » à « equipe-19 » (SPEC § 7.2).
EQUIPE_VALIDE = re.compile(r"accueil|equipe-(?:1[0-9]|[1-9])")


def verifier_equipe(racine):
    """equipe.toml existe et donne un identifiant valide."""
    que_faire = (
        'dans equipe.toml, écris equipe = "accueil" avant la constitution des '
        'équipes, puis equipe = "equipe-N", N étant le numéro de ton équipe (1 à 19).'
    )
    chemin = racine / "equipe.toml"
    if not chemin.is_file():
        return False, "équipe : equipe.toml est absent.", que_faire
    try:
        equipe = tomllib.loads(chemin.read_text(encoding="utf-8")).get("equipe")
    except (tomllib.TOMLDecodeError, UnicodeDecodeError):
        return False, "équipe : equipe.toml ne se lit pas.", que_faire
    if not isinstance(equipe, str) or not EQUIPE_VALIDE.fullmatch(equipe):
        return False, f"équipe : identifiant {equipe!r} non valide.", que_faire
    return True, f"équipe : {equipe}", None


def verifier_traces(racine):
    """Le kit peut écrire dans traces/ : il y crée un fichier provisoire, aussitôt effacé."""
    dossier = racine / "traces"
    try:
        dossier.mkdir(exist_ok=True)
        with tempfile.TemporaryFile(dir=dossier):
            pass
    except OSError:
        return (
            False,
            "traces : le kit ne peut pas écrire dans le dossier traces/.",
            "vérifie que traces/ est un dossier et que le dépôt n'est pas en lecture seule ; "
            "sinon, clone le dépôt à nouveau dans ton dossier personnel, hors de OneDrive ou iCloud.",
        )
    return True, "traces : dossier traces/ inscriptible", None


def fichiers_du_depot(racine):
    """Les fichiers suivis par git, et ceux qu'un `git add .` ajouterait. None sans git ou hors d'un dépôt."""
    try:
        resultat = subprocess.run(
            ["git", "--no-optional-locks", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            cwd=racine, capture_output=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if resultat.returncode != 0:
        return None
    return sorted({nom for nom in resultat.stdout.decode("utf-8", errors="replace").split("\0") if nom})


def verifier_secrets(racine):
    """Aucun fichier du dépôt, suivi ou prêt à l'être, ne contient un secret (SPEC § 7.2).

    Une clé de modèle se reconnaît à sa forme. La clé enregistrée sur cette
    machine se cherche aussi telle quelle, même si sa forme est inattendue.
    Une clé de portefeuille n'a pas de forme à elle : une empreinte de
    transaction a la même. Elle se cherche donc par comparaison exacte avec les
    portefeuilles de cette machine.
    """
    noms = fichiers_du_depot(racine)
    if noms is None:
        return True, "secret dans le dépôt : pas de dépôt git ici, rien ne peut partir dans un commit", None
    en_usage = cle.lire()
    de_portefeuille = portefeuilles.cles_de_la_machine()
    modele, portefeuille = [], []
    for nom in noms:
        try:
            texte = (racine / nom).read_bytes().decode("utf-8", errors="ignore")
        except OSError:
            continue  # un fichier supprimé, pas encore enregistré
        if cle.MOTIF_CLE.search(texte) or (en_usage and len(en_usage) >= 8 and en_usage in texte):
            modele.append(nom)
        elif any(une_cle.lower() in texte.lower() for une_cle in de_portefeuille):
            portefeuille.append(nom)
    if modele:
        return (
            False,
            f"secret dans le dépôt : {', '.join(modele)} contient ce qui ressemble à une clé du modèle.",
            "retire la clé de ce fichier avant tout commit ; elle vit dans ton dossier personnel, "
            "où uv run kit cle la range. Si elle est déjà poussée, préviens l'animateur : elle doit être révoquée.",
        )
    if portefeuille:
        return (
            False,
            f"secret dans le dépôt : {', '.join(portefeuille)} contient la clé d'un portefeuille de cette machine.",
            "retire-la de ce fichier avant tout commit : elle vit dans ton dossier personnel, hors du dépôt. "
            "Si elle est déjà poussée, préviens l'animateur.",
        )
    return True, f"secret dans le dépôt : aucun, dans les {len(noms)} fichiers suivis ou prêts à l'être", None


def verifier_portefeuilles():
    """Les deux portefeuilles de test existent sur cette machine (SPEC § 4)."""
    absents = [role for role in portefeuilles.ROLES if not portefeuilles.existe(role)]
    if absents:
        commandes = " puis ".join(f"uv run kit portefeuille creer {role}" for role in absents)
        quoi = " et ".join(absents)
        return False, f"portefeuilles : {quoi} {'absents' if len(absents) > 1 else 'absent'} de cette machine.", f"lance {commandes}."
    try:
        adresses = [f"{role} {portefeuilles.adresse(role)}" for role in portefeuilles.ROLES]
    except portefeuilles.PortefeuilleRefuse as refus:
        return False, "portefeuilles : un fichier de clé ne se lit pas.", str(refus)
    return True, f"portefeuilles : {', '.join(adresses)}", None


def verifier_reseau(racine):
    """Le réseau choisi est dans la liste fermée du kit (SPEC § 5.2)."""
    try:
        reseau = reglages.lire(racine).reseau
    except (reseaux.ReseauRefuse, reglages.ReglagesIllisibles) as refus:
        return False, "réseau : hors de la liste du kit, ou réglages illisibles.", str(refus)
    return True, f"réseau : {reseau.nom}, dans la liste du kit ({reseau.identifiant})", None


def signaler_traces_non_poussees(racine):
    """Une ligne d'information, qui ne fait jamais échouer le contrôle (SPEC § 7.4).

    Sans git, ou sans dépôt d'équipe auquel comparer, elle ne dit rien.
    """
    non_poussees = pousser.decompte(pousser.traces_non_poussees(racine) or [])
    if non_poussees:
        print(f"  INFO   traces non poussées : {non_poussees} ; pour les envoyer, uv run kit pousser")


def afficher(bon, texte, que_faire):
    print(f"  {'OK   ' if bon else 'ÉCHEC'}  {texte}")
    if not bon:
        print(f"         Que faire : {que_faire}")


def controler(racine=RACINE, hors_ligne=False):
    """Fait toutes les vérifications, les affiche, rend 0 (réussite) ou 1 (échec).

    hors_ligne : aucune vérification ne sort de la machine. Celles d'aujourd'hui
    n'en sortent jamais, le réseau local compris : l'option est acceptée, et le restera.
    """
    print("Contrôle du kit Agentic Payments")
    lignes = [
        verifier_equipe(racine), verifier_traces(racine), verifier_secrets(racine),
        verifier_portefeuilles(), verifier_reseau(racine),
    ]
    for ligne in lignes:
        afficher(*ligne)
    # L'essai demande les portefeuilles et un réseau valable : sans eux, les
    # lignes en échec ci-dessus disent déjà quoi faire.
    if all(bon for bon, _, _ in lignes[3:]):
        from kit import essai

        lignes.append(essai.controler(racine))
        afficher(*lignes[-1])
    signaler_traces_non_poussees(racine)
    reussi = all(bon for bon, _, _ in lignes)
    print("RÉUSSITE" if reussi else "ÉCHEC")
    return 0 if reussi else 1
