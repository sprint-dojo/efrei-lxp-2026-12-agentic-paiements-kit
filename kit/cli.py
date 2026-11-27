"""La commande `uv run kit` : une seule entrée, un verbe par action.

Codes de sortie : 0 pour une réussite, 1 pour un échec. Une erreur
inattendue s'affiche en une phrase ; --detail montre la trace Python.
"""

import logging
import platform
import re
import sys
import traceback
from importlib.metadata import requires, version

from kit import cle, controle, portefeuilles, pousser, reglages, reseaux

NOM_DU_PAQUET = "agentic-paiements-kit"

AIDE = """Kit Agentic Payments. Usage : uv run kit <commande>

  installer                            installe Python et les dépendances du kit ; ne demande rien
  controle                             vérifie l'installation point par point
  controle --hors-ligne                la même chose, sans sortir de la machine
  cle                                  enregistre ou remplace la clé du modèle
  pousser                              envoie les traces vers le dépôt de l'équipe
  portefeuille creer <rôle>            crée le portefeuille acheteur ou vendeur
  portefeuille adresse <rôle>          affiche son adresse
  portefeuille solde <rôle>            affiche son solde
  portefeuille doter <rôle> <montant>  le crédite, sur le réseau local
  facilitator                          lance le facilitator de poche du réseau local
  vendeur                              lance le vendeur de l'équipe, sur la machine seulement
  payer <url>                          demande une ressource, la paie si elle est payante
  essai                                joue la boucle entière : 402, paiement, règlement, 200

--reseau <nom> choisit le réseau d'une commande ; sans lui, c'est celui de
equipe/reglages.toml. Le kit ne connaît qu'un réseau : local.
Ajoute --detail à une commande pour voir le détail d'une erreur inattendue ;
pour pousser, ce que git a répondu."""

# Les options qui attendent une valeur : --reseau local.
A_VALEUR = {"--reseau"}


def regler_console():
    """Écrit en UTF-8 sur les trois systèmes, pour que les accents passent sous Windows."""
    for flux in (sys.stdout, sys.stderr):
        if hasattr(flux, "reconfigure"):
            flux.reconfigure(encoding="utf-8", errors="replace")


def regler_journaux(detail):
    """Les messages internes des bibliothèques, en anglais, ne s'affichent qu'avec --detail."""
    if detail:
        logging.basicConfig(level=logging.WARNING, format="  [%(name)s] %(message)s")
    else:
        for nom in ("x402", "web3", "httpx"):
            logging.getLogger(nom).addHandler(logging.NullHandler())


def phrase(texte):
    """Une phrase commence par une majuscule."""
    return texte[:1].upper() + texte[1:]


def dependances():
    """« nom version » pour chaque dépendance d'exécution du kit, d'après sa déclaration dans pyproject.toml."""
    noms = []
    for exigence in requires(NOM_DU_PAQUET) or []:
        if "extra ==" in exigence:
            continue  # une dépendance facultative, que le kit n'installe pas
        noms.append(re.match(r"[A-Za-z0-9._-]+", exigence).group())
    return [f"{nom} {version(nom)}" for nom in noms]


def installer(arguments, options):
    """Python et les dépendances sont déjà installés par `uv run` : on le confirme. Rien n'est demandé."""
    print("Installation du kit Agentic Payments")
    print(f"  OK     Python {platform.python_version()}")
    print(f"  OK     dépendances : {', '.join(dependances()) or 'aucune, la bibliothèque standard suffit'}")
    print("Installation terminée. Étape suivante : uv run kit portefeuille creer acheteur")
    return 0


def verifier(arguments, options):
    return controle.controler(hors_ligne="--hors-ligne" in options)


def enregistrer_cle(arguments, options):
    return cle.commande()


def envoyer(arguments, options):
    return pousser.pousser(detail="--detail" in options)


USAGE_PORTEFEUILLE = (
    "Usage : uv run kit portefeuille creer|adresse|solde <rôle>, ou doter <rôle> <montant>. "
    f"Les rôles : {' et '.join(portefeuilles.ROLES)}."
)


def portefeuille(arguments, options):
    """creer, adresse, solde, doter (SPEC § 5.1)."""
    action, *reste = arguments or [""]
    attendus = {"creer": 1, "adresse": 1, "solde": 1, "doter": 2}
    if attendus.get(action) != len(reste):
        print(USAGE_PORTEFEUILLE)
        return 1
    role = reste[0]
    try:
        if action == "creer":
            adresse = portefeuilles.creer(role)
            print(f"Portefeuille {role} créé. Son adresse : {adresse}")
            print(f"Sa clé est rangée dans {portefeuilles.fichier(role)}, hors du dépôt ; elle ne s'affiche jamais.")
            return 0
        if action == "adresse":
            print(portefeuilles.adresse(role))
            return 0
        reseau = reglages.lire().reseau
        if action == "solde":
            print(f"{role} : {portefeuilles.solde(role, reseau)} {reseau.symbole} sur le réseau {reseau.nom}")
            return 0
        try:
            nouveau = portefeuilles.doter(role, reste[1], reseau)
        except ValueError as erreur:
            if isinstance(erreur, portefeuilles.PortefeuilleRefuse):
                raise
            print(f"Montant refusé : {erreur}. Écris par exemple : uv run kit portefeuille doter {role} 5")
            return 1
        print(f"{role} doté de {reste[1]} {reseau.symbole} sur le réseau {reseau.nom}. Solde : {nouveau} {reseau.symbole}")
        return 0
    except (portefeuilles.PortefeuilleRefuse, reglages.ReglagesIllisibles) as erreur:
        print(phrase(str(erreur)))
        return 1


def facilitator(arguments, options):
    """Lance le facilitator de poche, au premier plan, jusqu'à Ctrl+C (SPEC § 5.3)."""
    from kit import facilitator as poche
    from kit import serveurs

    try:
        reglage = reglages.lire()
        if reglage.reseau is not reseaux.LOCAL:
            print(f"Le facilitator de poche ne sert que le réseau local, pas {reglage.reseau.nom}. Relance avec --reseau local.")
            return 1
        _, port = poche.adresse_d_ecoute(reglage.facilitator)
        prise = serveurs.ouvrir(port)  # un port pris se dit avant tout le reste
        prise.close()
    except (ValueError, serveurs.PortPris) as erreur:
        print(phrase(str(erreur)))
        return 1
    application = poche.application(bavard=True)
    print(f"Facilitator de poche du réseau local, à l'écoute sur {reglage.facilitator}.")
    print("Il écrit les règlements dans local/registre.json. Ctrl+C pour l'arrêter.")
    serveurs.servir(application, port, detail="--detail" in options)
    print("Facilitator arrêté.")
    return 0


def vendeur(arguments, options):
    """Lance le vendeur de l'équipe, au premier plan, jusqu'à Ctrl+C (SPEC § 5.4)."""
    from kit import chargeur, essai, serveurs

    try:
        reglage = reglages.lire()
        portefeuilles.adresse("vendeur")
        serveurs.ouvrir(reglage.port_vendeur or 4021).close()  # un port pris se dit avant tout le reste
        app = chargeur.charger("vendeur").app
        chemin = essai.route_payante(app)
    except (ValueError, serveurs.PortPris, chargeur.ChargementImpossible, essai.Echec) as erreur:
        print(phrase(str(erreur)))
        return 1
    url = f"http://{serveurs.HOTE}:{reglage.port_vendeur or 4021}"
    print(f"Vendeur de l'équipe, à l'écoute sur {url}, réseau {reglage.reseau.nom}.")
    print(f"Route payante : {url}{chemin}, au prix de {reglage.prix}. Ctrl+C pour l'arrêter.")
    if reglage.reseau is reseaux.LOCAL:
        print("Le facilitator de poche doit tourner : uv run kit facilitator, dans un autre terminal.")
    serveurs.servir(app, reglage.port_vendeur or 4021, detail="--detail" in options)
    print("Vendeur arrêté.")
    return 0


def payer(arguments, options):
    from kit import achat

    return achat.commande(arguments, options)


def essayer(arguments, options):
    from kit import essai

    return essai.commande(arguments, options)


# Chaque verbe : la fonction qui le traite, les options qu'il accepte, et
# s'il prend des arguments.
VERBES = {
    "installer": (installer, [], False),
    "controle": (verifier, ["--hors-ligne", "--reseau"], False),
    "cle": (enregistrer_cle, [], False),
    "pousser": (envoyer, ["--detail"], False),
    "portefeuille": (portefeuille, ["--reseau"], True),
    "facilitator": (facilitator, ["--reseau", "--detail"], False),
    "vendeur": (vendeur, ["--reseau", "--detail"], False),
    "payer": (payer, ["--reseau", "--detail"], True),
    "essai": (essayer, ["--reseau", "--detail"], False),
}


def separer(verbe, mots, permises):
    """(arguments, options) ; options vaut {nom : True ou valeur}. Rend un message à la place si l'appel ne va pas."""
    arguments, options = [], {}
    mots = list(mots)
    while mots:
        mot = mots.pop(0)
        if not mot.startswith("--"):
            arguments.append(mot)
            continue
        nom, egal, valeur = mot.partition("=")
        if nom not in permises:
            return f"Option inconnue pour {verbe} : {nom}. Lance uv run kit pour voir les options."
        if nom in A_VALEUR:
            if not egal:
                if not mots or mots[0].startswith("--"):
                    return f"L'option {nom} attend une valeur, par exemple : {nom} local."
                valeur = mots.pop(0)
            options[nom] = valeur
        else:
            options[nom] = True
    return arguments, options


def main(argv=None):
    regler_console()
    arguments = sys.argv[1:] if argv is None else list(argv)
    detail = "--detail" in arguments
    arguments = [a for a in arguments if a != "--detail"]
    regler_journaux(detail)
    if not arguments or arguments[0] in ("-h", "--help", "aide"):
        print(AIDE)
        return 0
    verbe, mots = arguments[0], arguments[1:]
    if verbe not in VERBES:
        print(f"Commande inconnue : {verbe}. Voici les commandes du kit.\n")
        print(AIDE)
        return 1
    fonction, permises, prend_des_arguments = VERBES[verbe]
    lus = separer(verbe, mots, permises)
    if isinstance(lus, str):
        print(lus)
        return 1
    if lus[0] and not prend_des_arguments:
        print(f"Argument en trop pour {verbe} : {' '.join(lus[0])}. Lance uv run kit pour voir l'usage.")
        return 1
    if detail and "--detail" in permises:
        lus[1]["--detail"] = True  # ce verbe s'en sert aussi : pousser y montre ce que git a répondu
    try:
        reglages.choisir_reseau(lus[1].get("--reseau"))
    except reseaux.ReseauRefuse as refus:
        print(f"Réseau refusé : {refus}")
        return 1
    try:
        return fonction(*lus)
    except KeyboardInterrupt:
        print("\nInterrompu.")
        return 1
    except reseaux.ReseauRefuse as refus:
        print(f"Réseau refusé : {refus}")
        return 1
    except Exception as erreur:
        if detail:
            traceback.print_exc()
        else:
            print(f"Erreur inattendue : {erreur}")
            print("Relance la même commande avec --detail, et montre le résultat à l'animateur.")
        return 1
    finally:
        reglages.choisir_reseau(None)
