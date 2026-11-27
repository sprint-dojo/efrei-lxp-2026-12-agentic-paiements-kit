"""L'essai : `uv run kit essai`, la boucle entière d'une seule commande (SPEC § 5.5).

Il lance le facilitator de poche et le vendeur de l'équipe, chacun dans un
fil d'exécution de ce programme, sur un port libre de 127.0.0.1 ; il paie une
fois avec l'acheteur de l'équipe ; il vérifie le 402, le règlement, le 200,
et que les soldes ont bougé du prix ; il arrête ce qu'il a lancé. Rien ne
survit à la commande, et les ports sont rendus.

Le contrôle joue le même essai, sur une copie du registre : il ne dépense
rien, et n'écrit pas de trace.
"""

import os
import shutil
import tempfile
from contextlib import ExitStack
from pathlib import Path

from kit import RACINE, achat, chargeur, facilitator, portefeuilles, registre, reglages, reseaux, serveurs

PLAFOND = ("le prix dépasse sans doute le plafond par paiement que la bibliothèque x402 pose par défaut, 1 dollar : "
           "baisse-le dans equipe/reglages.toml")
DOTER = "dote l'acheteur : uv run kit portefeuille doter acheteur 5 --reseau local"
HEURE = "vérifie que l'heure de cette machine est juste, puis relance"

# Les raisons de refus du protocole, et ce qu'elles veulent dire ici.
CAUSES = {
    "invalid_exact_evm_insufficient_balance": ("solde insuffisant", DOTER),
    "invalid_exact_evm_nonce_already_used": ("autorisation déjà réglée", "relance : chaque paiement signe une autorisation neuve"),
    "invalid_exact_evm_payload_signature": ("signature refusée", "equipe/acheteur.py doit signer avec le portefeuille acheteur"),
    "invalid_exact_evm_payload_authorization_valid_before": ("autorisation expirée", HEURE),
    "invalid_exact_evm_payload_authorization_valid_after": ("autorisation pas encore valable", HEURE),
}


class Echec(Exception):
    def __init__(self, cause, que_faire):
        super().__init__(cause)
        self.cause, self.que_faire = cause, que_faire


def route_payante(app):
    """La première route GET payante de l'application du vendeur, d'après son intergiciel x402."""
    for intergiciel in getattr(app, "user_middleware", []):
        routes = intergiciel.kwargs.get("routes")
        if routes is None:
            continue
        if not isinstance(routes, dict):
            return "/"  # une seule règle pour toutes les routes
        for motif in routes:
            methode, _, chemin = motif.partition(" ")
            if methode.upper() in ("GET", "*") and chemin:
                return chemin.replace("*", "essai")
    raise Echec("equipe/vendeur.py n'a aucune route GET payante.",
                "garde au moins une entrée « GET /… » dans son dictionnaire routes.")


def soldes(reseau):
    return {role: portefeuilles.solde(role, reseau) for role in portefeuilles.ROLES}


def jouer(racine=RACINE, tracer=True, detail=False, dire=lambda *_: None):
    """Joue l'essai. dire(bon, texte, que_faire) reçoit chaque étape. Lève Echec, avec la cause."""
    reseau = reglages.lire(racine).reseau
    absents = [role for role in portefeuilles.ROLES if not portefeuilles.existe(role)]
    if absents:
        raise Echec(f"le portefeuille {absents[0]} n'existe pas.", f"lance uv run kit portefeuille creer {absents[0]}")
    with ExitStack() as pile:
        if reseau is reseaux.LOCAL:
            poche = pile.enter_context(serveurs.EnFond(facilitator.application(reseau), detail=detail))
            reglages.choisir_facilitator(poche.url)
            pile.callback(reglages.choisir_facilitator, None)
            dire(True, f"facilitator de poche lancé sur {poche.url}", None)
        try:
            app = chargeur.charger("vendeur", racine).app
        except chargeur.ChargementImpossible as panne:
            raise Echec(str(panne), "corrige equipe/vendeur.py, ou reprends celui du kit.") from panne
        chemin = route_payante(app)
        vendeur = pile.enter_context(serveurs.EnFond(app, detail=detail))
        dire(True, f"vendeur lancé sur {vendeur.url}", None)
        avant = soldes(reseau)
        resultat, evenements, ecoute = achat.acheter(vendeur.url + chemin, racine, tracer=tracer, detail=detail)
    apres = soldes(reseau)
    juger(evenements, resultat, ecoute, avant, apres, reseau, chemin, dire)


def juger(evenements, resultat, ecoute, avant, apres, reseau, chemin, dire):
    """Lit les événements de l'appel, étape par étape, et lève Echec à la première qui manque."""
    par_nom = {e["event"]: e for e in evenements}
    demande, paiement, livraison = par_nom.get("request"), par_nom.get("payment"), par_nom.get("delivery")
    motif = ecoute.taire(resultat["motif"])
    if resultat["statut"] == "erreur" and (demande is None or demande["http_status"] != 402):
        raise Echec(motif or "l'acheteur n'a pas pu appeler le vendeur.", "relance avec --detail pour en savoir plus.")
    if demande["http_status"] != 402:
        raise Echec(f"GET {chemin} a répondu {demande['http_status']} au lieu de 402 : la route n'est pas payante.",
                    "regarde le dictionnaire routes de equipe/vendeur.py.")
    dire(True, f"402 : GET {chemin} coûte {demande['amount']} {demande['asset']}, à payer à {demande['payee']}", None)
    if paiement is None:
        raise Echec(motif or "l'acheteur n'a rien payé.", PLAFOND)
    if paiement["payment_status"] != "success":
        code = paiement["payment_status"]
        cause, que_faire = CAUSES.get(code, (f"paiement refusé ({code or 'sans raison donnée'})",
                                             "relance avec --detail, et montre le résultat à l'animateur."))
        raise Echec(f"{cause} ({code})" if code in CAUSES else cause, que_faire)
    dire(True, f"paiement signé par l'acheteur {paiement['payer']}, présenté au vendeur", None)
    dire(True, f"règlement : transaction {paiement['tx_hash']}", None)
    if livraison["delivery"] != "delivered":
        raise Echec(f"réglé, mais rien n'est livré ({livraison['http_status']}) : {motif}",
                    "regarde la route payante de equipe/vendeur.py, ou relance avec --detail.")
    dire(True, f"{livraison['http_status']} : livré, {ecoute.taire(resultat['contenu'])[:80]}", None)
    prix = registre.en_unites(demande["amount"], reseau.decimales)
    bouge = {role: registre.en_unites(apres[role], reseau.decimales) - registre.en_unites(avant[role], reseau.decimales)
             for role in avant}
    texte = ", ".join(f"{role} {avant[role]} → {apres[role]}" for role in avant) + f" {reseau.symbole}"
    if bouge != {"acheteur": -prix, "vendeur": prix}:
        raise Echec(f"les soldes n'ont pas bougé du prix : {texte}.", "relance avec --detail, et montre le résultat à l'animateur.")
    dire(True, f"soldes : {texte}", None)


def afficher(bon, texte, que_faire):
    print(f"  {'OK   ' if bon else 'ÉCHEC'}  {texte}")
    if que_faire:
        print(f"         Que faire : {que_faire}")


def commande(arguments, options):
    """uv run kit essai : RÉUSSITE (code 0) ou ÉCHEC (code 1), avec la cause."""
    try:
        reseau = reglages.lire().reseau
    except (reseaux.ReseauRefuse, reglages.ReglagesIllisibles) as refus:
        print(f"ÉCHEC : {refus}")
        return 1
    print(f"Essai de la boucle de paiement, sur le réseau {reseau.nom}")
    try:
        jouer(detail="--detail" in options, dire=afficher)
    except (Echec, serveurs.PortPris, registre.RegistreIllisible) as echec:
        cause = getattr(echec, "cause", str(echec))
        afficher(False, cause, getattr(echec, "que_faire", None))
        print(f"ÉCHEC : {cause}")
        return 1
    print("RÉUSSITE")
    return 0


def controler(racine=RACINE):
    """La ligne du contrôle : l'essai sur le réseau local réussit, joué sur une copie du registre (SPEC § 4)."""
    with tempfile.TemporaryDirectory() as dossier:
        if registre.fichier().is_file():
            shutil.copy2(registre.fichier(), Path(dossier) / "registre.json")
        avant_env, avant_reseau = os.environ.get(registre.VARIABLE), reglages._reseau_choisi
        os.environ[registre.VARIABLE] = dossier
        reglages.choisir_reseau("local")
        try:
            jouer(racine, tracer=False)
        except (Echec, serveurs.PortPris, registre.RegistreIllisible) as echec:
            return False, f"essai sur le réseau local : {getattr(echec, 'cause', echec)}", getattr(
                echec, "que_faire", "relance uv run kit essai, et lis la cause.")
        finally:
            reglages._reseau_choisi = avant_reseau
            if avant_env is None:
                os.environ.pop(registre.VARIABLE, None)
            else:
                os.environ[registre.VARIABLE] = avant_env
    return True, "essai sur le réseau local : 402, paiement réglé, 200, soldes justes (sur une copie du registre)", None
