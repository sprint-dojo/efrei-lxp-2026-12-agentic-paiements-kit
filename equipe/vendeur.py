"""Le vendeur de l'équipe : un service web, une route gratuite, une route payante.

uv run kit vendeur le lance, sur la machine seulement (127.0.0.1). Sans
paiement, la route payante répond 402 et dit ce qu'elle attend. L'acheteur
signe alors une autorisation et redemande ; le vendeur confie l'autorisation
au facilitator, qui la vérifie, puis la règle une fois la réponse prête.

Le prix, le réseau et l'adresse du facilitator sont dans reglages.toml :
d'un réseau à l'autre, ce fichier ne change pas.
"""

import random
from pathlib import Path

import kit
from fastapi import FastAPI
from kit import portefeuilles, reglages
from x402.http import FacilitatorConfig, HTTPFacilitatorClient, PaymentOption
from x402.http.middleware.fastapi import PaymentMiddlewareASGI
from x402.http.types import RouteConfig
from x402.mechanisms.evm.exact import ExactEvmServerScheme
from x402.server import x402ResourceServer

REGLAGES = reglages.lire()

# Ce qui est vendu, sans intérêt propre : une ligne d'un petit fichier inventé.
PROVERBES = (Path(kit.__file__).parent / "proverbes.txt").read_text(encoding="utf-8").splitlines()

# Le vendeur ne vérifie rien lui-même : il s'en remet au facilitator.
serveur = x402ResourceServer(HTTPFacilitatorClient(FacilitatorConfig(url=REGLAGES.facilitator)))
serveur.register(REGLAGES.reseau.identifiant, ExactEvmServerScheme())

# Les routes payantes, et pour chacune : le prix, le réseau, qui reçoit le paiement.
routes = {
    "GET /proverbe": RouteConfig(
        accepts=[PaymentOption(
            scheme="exact", price=REGLAGES.prix, network=REGLAGES.reseau.identifiant,
            pay_to=portefeuilles.adresse("vendeur"),
        )],
        mime_type="application/json",
        description="Un proverbe inventé",
    ),
}

app = FastAPI()
app.add_middleware(PaymentMiddlewareASGI, routes=routes, server=serveur)


@app.get("/")
def accueil():
    # Gratuite : aucune entrée de routes ne la couvre.
    return {"message": "Bonjour. La route /proverbe est payante."}


@app.get("/proverbe")
def proverbe():
    # On n'arrive ici qu'avec une autorisation vérifiée par le facilitator.
    return {"proverbe": random.choice(PROVERBES)}
