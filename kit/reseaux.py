"""Les réseaux que le kit connaît : une liste fermée (SPEC § 5.2).

À ce lot, un seul nom y figure : « local », le réseau de poche du kit, qui
tient sur la machine. Tout autre nom est refusé. Ajouter un réseau se décide
dans SPEC.md, pas dans le code.

Le réseau local se présente au protocole x402 comme une chaîne EVM, sous un
identifiant qu'aucun réseau public ne porte. Une autorisation signée pour lui
ne vaut nulle part ailleurs : l'identifiant du réseau et l'adresse du jeton
font partie des données signées.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Reseau:
    nom: str  # ce que l'on tape : --reseau local
    identifiant: str  # le nom que le protocole lui donne, au format CAIP-2
    jeton: str  # l'adresse du contrat du jeton
    nom_du_jeton: str  # le nom et la version signés dans le domaine EIP-712
    version_du_jeton: str
    symbole: str
    decimales: int


# 402402 : aucune chaîne publique ne porte cet identifiant (registre public
# des chaînes, ethereum-lists/chains sur GitHub, lu le 27 novembre 2026).
# Le jeton a six décimales, comme l'USDC. Son adresse est choisie pour se
# reconnaître ; aucun contrat n'y vit, le registre de la machine en tient lieu.
LOCAL = Reseau(
    nom="local",
    identifiant="eip155:402402",
    jeton="0x0000000000000000000000000000000000402402",
    nom_du_jeton="Jeton local",
    version_du_jeton="1",
    symbole="LOCAL",
    decimales=6,
)

RESEAUX = {LOCAL.nom: LOCAL}


class ReseauRefuse(ValueError):
    """Un nom de réseau hors de la liste du kit."""


def choisir(nom):
    """Le réseau de ce nom ; ReseauRefuse s'il n'est pas dans la liste."""
    if nom not in RESEAUX:
        raise ReseauRefuse(
            f"le réseau {nom!r} n'est pas dans la liste du kit, qui ne connaît que "
            f"{', '.join(RESEAUX)}. Relance la commande avec --reseau local."
        )
    return RESEAUX[nom]


def declarer_jeton(reseau):
    """Inscrit le jeton du réseau dans la table des jetons que x402 connaît.

    Sans cela, la bibliothèque ne saurait pas convertir un prix en dollars
    vers ce jeton, et son client refuserait de payer dans un jeton inconnu.
    Inscrit, il est traité comme l'USDC d'un réseau de test, avec les mêmes
    garde-fous par défaut, dont le plafond par paiement : le kit n'en ajoute
    aucun et n'en retire aucun (SPEC § 5.4).
    """
    from x402.mechanisms.evm import DEFAULT_ASSETS

    DEFAULT_ASSETS.setdefault(reseau.identifiant, [{
        "asset": reseau.jeton,
        "name": reseau.nom_du_jeton,
        "version": reseau.version_du_jeton,
        "decimals": reseau.decimales,
        "symbol": reseau.symbole,
    }])
