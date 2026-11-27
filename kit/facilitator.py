"""Le facilitator de poche du réseau local : `uv run kit facilitator` (SPEC § 5.3).

Un facilitator reçoit du vendeur une autorisation de paiement signée par
l'acheteur. Il la vérifie, puis la règle. Celui-ci parle la même interface que
le facilitator public, trois points d'entrée :

    GET  /supported   ce qu'il sait faire : schémas de paiement et réseaux
    POST /verify      l'autorisation est-elle valable ? Rien n'est écrit.
    POST /settle      la régler : le paiement a lieu.

La vérification est celle de la bibliothèque x402, la même que pour un réseau
de test : son schéma « exact » contrôle le destinataire, le montant, la
fenêtre de validité et la signature EIP-712 du payeur. Ce que fait une chaîne,
lire un solde et exécuter le transfert, est tenu ici par SignataireRegistre :
il joue le contrat du jeton, et écrit au registre (local/registre.json) au
lieu d'une chaîne. Comme le contrat de l'USDC, il refuse une signature qui ne
vient pas du payeur, un solde insuffisant, une autorisation expirée ou pas
encore valable, une autorisation déjà réglée.

Limite assumée : ce n'est pas une chaîne. Ni frais, ni délais, ni blocs.
"""

import secrets
import time
from urllib.parse import urlsplit

from kit import registre
from kit.reseaux import LOCAL


class Refus(Exception):
    """Ce que le contrat du jeton refuse.

    Le message contient les mots de refus du contrat de l'USDC : la
    bibliothèque les reconnaît et en tire la raison qu'elle renvoie.
    """

    def __init__(self, raison):
        super().__init__(f"execution reverted: {raison}")


class SignataireRegistre:
    """Ce que le schéma « exact » de x402 attend d'une chaîne, tenu par le registre.

    L'interface est FacilitatorEvmSigner (x402/mechanisms/evm/signer.py).
    """

    def __init__(self, reseau=LOCAL):
        self.reseau = reseau
        self.recus = {}  # transaction -> reçu, pour wait_for_transaction_receipt

    # --- Ce qu'une chaîne dit d'elle-même ---

    def get_chain_id(self):
        return int(self.reseau.identifiant.split(":")[1])

    def get_addresses(self):
        return []  # aucune transaction n'est soumise : le facilitator de poche n'a pas de portefeuille

    def get_code(self, adresse):
        # Le jeton est un contrat ; toute autre adresse est un portefeuille ordinaire.
        return b"\x01" if self.est_le_jeton(adresse) else b""

    def get_balance(self, adresse, jeton):
        return registre.solde(registre.lire(self.reseau), adresse, self.reseau)

    def est_le_jeton(self, adresse):
        return adresse.lower() == self.reseau.jeton.lower()

    # --- Les fonctions du contrat du jeton ---

    def read_contract(self, adresse, abi, fonction, *arguments):
        if not self.est_le_jeton(adresse):
            raise Refus(f"aucun contrat à l'adresse {adresse} sur le réseau local")
        if fonction == "balanceOf":
            return self.get_balance(arguments[0], adresse)
        if fonction == "authorizationState":
            return self.deja_reglee(registre.lire(self.reseau), arguments[0], arguments[1])
        if fonction == "name":
            return self.reseau.nom_du_jeton
        if fonction == "version":
            return self.reseau.version_du_jeton
        if fonction == "transferWithAuthorization":
            # Une simulation : le contrat dirait-il oui ? Rien n'est écrit.
            self.controler(registre.lire(self.reseau), *arguments)
            return None
        raise Refus(f"le jeton local n'a pas de fonction {fonction}")

    def write_contract(self, adresse, abi, fonction, *arguments, data_suffix=None):
        if not self.est_le_jeton(adresse) or fonction != "transferWithAuthorization":
            raise Refus(f"le réseau local n'exécute que transferWithAuthorization sur son jeton, pas {fonction}")
        # Le contrôle et l'écriture se font sous le même verrou : deux règlements
        # de la même autorisation ne passent jamais tous deux.
        with registre.modifier(self.reseau) as etat:
            payeur, destinataire, valeur, nonce = self.controler(etat, *arguments)
            registre.fixer_solde(etat, payeur, registre.solde(etat, payeur, self.reseau) - valeur, self.reseau)
            registre.fixer_solde(etat, destinataire, registre.solde(etat, destinataire, self.reseau) + valeur, self.reseau)
            transaction = "0x" + secrets.token_hex(32)
            etat["reglees"].append({
                "payeur": payeur.lower(),
                "nonce": "0x" + nonce.hex(),
                "destinataire": destinataire.lower(),
                "montant": registre.en_texte(valeur, self.reseau.decimales),
                "transaction": transaction,
                "horodatage": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            })
        self.recus[transaction] = self.recu(transaction, payeur, destinataire, valeur, len(etat["reglees"]))
        return transaction

    def wait_for_transaction_receipt(self, transaction):
        return self.recus[transaction]

    def send_transaction(self, destinataire, donnees):
        raise Refus("le réseau local ne déploie aucun contrat")

    def verify_typed_data(self, adresse, domaine, types, type_principal, message, signature):
        from x402.mechanisms.evm.verify import verify_typed_data_strict

        return verify_typed_data_strict(self, adresse, domaine, types, type_principal, message, signature)

    # --- Ce que vérifie le contrat de l'USDC, dans son ordre ---

    def controler(self, etat, payeur, destinataire, valeur, valide_apres, valide_avant, nonce, *signature):
        """Lève Refus si le transfert serait refusé ; rend (payeur, destinataire, valeur, nonce) sinon."""
        from x402.mechanisms.evm.eip712 import hash_eip3009_authorization
        from x402.mechanisms.evm.types import ExactEIP3009Authorization
        from x402.mechanisms.evm.verify import verify_eoa_signature

        maintenant = int(time.time())
        if maintenant <= int(valide_apres):
            raise Refus("authorization is not yet valid")
        if maintenant >= int(valide_avant):
            raise Refus("authorization is expired")
        if self.deja_reglee(etat, payeur, nonce):
            raise Refus("authorization is used or canceled")
        # Deux écritures de la signature : (v, r, s), ou les 65 octets d'un coup.
        octets = signature[1] + signature[2] + bytes([signature[0]]) if len(signature) == 3 else signature[0]
        autorisation = ExactEIP3009Authorization(
            from_address=payeur, to=destinataire, value=str(valeur), valid_after=str(valide_apres),
            valid_before=str(valide_avant), nonce="0x" + nonce.hex(),
        )
        empreinte = hash_eip3009_authorization(
            autorisation, self.get_chain_id(), self.reseau.jeton, self.reseau.nom_du_jeton, self.reseau.version_du_jeton,
        )
        try:
            signee_par_le_payeur = verify_eoa_signature(empreinte, octets, payeur)
        except ValueError:
            signee_par_le_payeur = False
        if not signee_par_le_payeur:
            raise Refus("invalid signature")
        if registre.solde(etat, payeur, self.reseau) < int(valeur):
            raise Refus("transfer amount exceeds balance")
        return payeur, destinataire, int(valeur), nonce

    def deja_reglee(self, etat, payeur, nonce):
        nonce = "0x" + nonce.hex()
        return any(r["payeur"] == payeur.lower() and r["nonce"] == nonce for r in etat["reglees"])

    def recu(self, transaction, payeur, destinataire, valeur, bloc):
        """Le reçu d'une transaction, avec l'événement Transfer qu'émettrait le contrat."""
        from x402.mechanisms.evm.exact.eip3009_utils import ERC20_TRANSFER_EVENT_TOPIC
        from x402.mechanisms.evm.types import TransactionReceipt

        def sur_32_octets(adresse):
            return "0x" + adresse.lower().removeprefix("0x").rjust(64, "0")

        transfert = {
            "address": self.reseau.jeton,
            "topics": [ERC20_TRANSFER_EVENT_TOPIC, sur_32_octets(payeur), sur_32_octets(destinataire)],
            "data": "0x" + valeur.to_bytes(32, "big").hex(),
        }
        return TransactionReceipt(status=1, block_number=bloc, tx_hash=transaction, logs=[transfert])


# --- Le service web -----------------------------------------------------------


def application(reseau=LOCAL, bavard=False):
    """L'application FastAPI du facilitator de poche, sur le modèle de l'exemple de la bibliothèque."""
    from fastapi import FastAPI, HTTPException
    from pydantic import BaseModel, ValidationError
    from x402 import x402FacilitatorSync
    from x402.mechanisms.evm.exact import ExactEvmFacilitatorScheme
    from x402.schemas import (
        SchemeNotFoundError,
        SettleResponse,
        VerifyResponse,
        parse_payment_payload,
        parse_payment_requirements,
    )

    facilitator = x402FacilitatorSync()
    facilitator.register([reseau.identifiant], ExactEvmFacilitatorScheme(SignataireRegistre(reseau)))
    app = FastAPI(title="Facilitator de poche", docs_url=None, redoc_url=None, openapi_url=None)

    class Demande(BaseModel):
        paymentPayload: dict
        paymentRequirements: dict

    def lire(demande):
        try:
            paiement = parse_payment_payload(demande.paymentPayload)
            return paiement, parse_payment_requirements(paiement.x402_version, demande.paymentRequirements)
        except (ValidationError, ValueError) as erreur:
            raise HTTPException(status_code=400, detail=str(erreur)) from erreur

    def dire(texte):
        if bavard:
            print(f"  {texte}", flush=True)

    @app.get("/supported")
    def ce_qu_il_sait_faire():
        reponse = facilitator.get_supported()
        return {
            "kinds": [sorte.model_dump(by_alias=True, exclude_none=True) for sorte in reponse.kinds],
            "extensions": reponse.extensions,
            "signers": reponse.signers,
        }

    @app.post("/verify")
    def verifier(demande: Demande):
        paiement, exigences = lire(demande)
        try:
            reponse = facilitator.verify(paiement, exigences)
        except SchemeNotFoundError:
            reponse = VerifyResponse(is_valid=False, invalid_reason="unsupported_scheme")
        dire(f"vérification : {'valable' if reponse.is_valid else 'refusée, ' + str(reponse.invalid_reason)}")
        return reponse.model_dump(by_alias=True, exclude_none=True)

    @app.post("/settle")
    def regler(demande: Demande):
        paiement, exigences = lire(demande)
        try:
            reponse = facilitator.settle(paiement, exigences)
        except SchemeNotFoundError:
            reponse = SettleResponse(success=False, error_reason="unsupported_scheme",
                                     network=exigences.network, transaction="")
        dire(f"règlement : {'fait, transaction ' + reponse.transaction if reponse.success else 'refusé, ' + str(reponse.error_reason)}")
        return reponse.model_dump(by_alias=True, exclude_none=True)

    return app


def adresse_d_ecoute(url):
    """(hôte, port) d'une adresse http://127.0.0.1:port ; ValueError pour toute autre machine."""
    morceaux = urlsplit(url)
    if morceaux.scheme != "http" or morceaux.hostname != "127.0.0.1" or not morceaux.port:
        raise ValueError(
            f"le facilitator de poche n'écoute que sur la machine, à une adresse de la forme "
            f"http://127.0.0.1:4022 ; equipe/reglages.toml donne {url!r}. Corrige ce réglage."
        )
    return morceaux.hostname, morceaux.port
