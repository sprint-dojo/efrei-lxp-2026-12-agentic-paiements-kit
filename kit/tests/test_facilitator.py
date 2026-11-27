"""Le facilitator de poche : la vraie vérification, chaque refus avec sa raison, un règlement par autorisation.

Les autorisations sont signées comme les signe le client de la bibliothèque
x402 : mêmes données EIP-712, même signataire. Les requêtes passent par
l'interface HTTP du facilitator, sur 127.0.0.1, comme celles du vendeur.
"""

import json
import socket
import time
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest
from eth_account import Account
from x402.mechanisms.evm import EthAccountSigner
from x402.mechanisms.evm.eip712 import build_typed_data_for_signing
from x402.mechanisms.evm.types import ExactEIP3009Authorization, ExactEIP3009Payload
from x402.mechanisms.evm.utils import create_nonce
from x402.schemas import PaymentPayload, PaymentRequirements

from kit import cli, facilitator, portefeuilles, registre, reglages, serveurs
from kit.reseaux import LOCAL

PRIX = "10000"  # 0.01 jeton, en plus petites unités


@pytest.fixture
def poche():
    """Un client HTTP du facilitator de poche, lancé pour le test sur un port libre de 127.0.0.1."""
    with serveurs.EnFond(facilitator.application()) as service, httpx.Client(base_url=service.url, timeout=30) as client:
        yield client


@pytest.fixture
def comptes(portefeuilles_dotes):
    return portefeuilles.compte("acheteur"), portefeuilles.compte("vendeur")


def exigences(vendeur, montant=PRIX):
    """Ce que le vendeur demande, comme le dirait son 402."""
    return PaymentRequirements(
        scheme="exact", network=LOCAL.identifiant, asset=LOCAL.jeton, amount=montant, pay_to=vendeur.address,
        max_timeout_seconds=300, extra={"name": LOCAL.nom_du_jeton, "version": LOCAL.version_du_jeton},
    )


def autoriser(signataire, exigence, payeur=None, valide_apres="0", valide_avant=None):
    """Une autorisation EIP-3009 signée par signataire ; payeur la dit venir de quelqu'un d'autre."""
    autorisation = ExactEIP3009Authorization(
        from_address=(payeur or signataire).address, to=exigence.pay_to, value=exigence.amount,
        valid_after=valide_apres, valid_before=valide_avant or str(int(time.time()) + 300), nonce=create_nonce(),
    )
    donnees = build_typed_data_for_signing(autorisation, 402402, LOCAL.jeton, LOCAL.nom_du_jeton, LOCAL.version_du_jeton)
    signature = "0x" + EthAccountSigner(signataire).sign_typed_data(*donnees).hex()
    return PaymentPayload(x402_version=2, payload=ExactEIP3009Payload(autorisation, signature).to_dict(), accepted=exigence)


def corps(paiement):
    return {
        "x402Version": 2,
        "paymentPayload": paiement.model_dump(by_alias=True, exclude_none=True),
        "paymentRequirements": paiement.accepted.model_dump(by_alias=True, exclude_none=True),
    }


def soldes():
    return portefeuilles.solde("acheteur", LOCAL), portefeuilles.solde("vendeur", LOCAL)


def test_ce_qu_il_sait_faire(poche):
    reponse = poche.get("/supported")
    assert reponse.status_code == 200
    assert reponse.json() == {
        "kinds": [{"x402Version": 2, "scheme": "exact", "network": "eip155:402402"}],
        "extensions": [],
        "signers": {"eip155:*": []},
    }


def test_verifier_puis_regler(poche, comptes):
    acheteur, vendeur = comptes
    paiement = autoriser(acheteur, exigences(vendeur))

    verification = poche.post("/verify", json=corps(paiement))
    assert verification.json() == {"isValid": True, "payer": acheteur.address}
    assert soldes() == ("5", "0")  # vérifier n'écrit rien

    reglement = poche.post("/settle", json=corps(paiement)).json()
    assert reglement["success"] is True and reglement["network"] == "eip155:402402"
    assert reglement["payer"] == acheteur.address
    assert soldes() == ("4.99", "0.01")
    (regle,) = registre.lire(LOCAL)["reglees"]
    assert regle["transaction"] == reglement["transaction"]
    assert regle["payeur"] == acheteur.address.lower() and regle["montant"] == "0.01"
    assert regle["nonce"] == paiement.payload["authorization"]["nonce"]
    # La signature est un secret : le registre ne la garde pas.
    signature = paiement.payload["signature"]
    assert signature.removeprefix("0x").lower() not in registre.fichier().read_text(encoding="utf-8").lower()


def refuser(comptes, cas):
    """Une autorisation que le réseau de test refuserait, et la raison qu'il donnerait."""
    acheteur, vendeur = comptes
    exigence = exigences(vendeur)
    if cas == "signature d'un autre":
        intrus = Account.create()
        return autoriser(intrus, exigence, payeur=acheteur), "invalid_exact_evm_payload_signature"
    if cas == "solde insuffisant":
        return autoriser(vendeur, exigence), "invalid_exact_evm_insufficient_balance"
    if cas == "expirée":
        return autoriser(acheteur, exigence, valide_avant=str(int(time.time()) - 1)), \
            "invalid_exact_evm_payload_authorization_valid_before"
    if cas == "pas encore valable":
        return autoriser(acheteur, exigence, valide_apres=str(int(time.time()) + 3600)), \
            "invalid_exact_evm_payload_authorization_valid_after"
    raise AssertionError(cas)


@pytest.mark.parametrize("cas", ["signature d'un autre", "solde insuffisant", "expirée", "pas encore valable"])
def test_refus(poche, comptes, cas):
    paiement, raison = refuser(comptes, cas)

    verification = poche.post("/verify", json=corps(paiement)).json()
    assert verification["isValid"] is False and verification["invalidReason"] == raison
    reglement = poche.post("/settle", json=corps(paiement)).json()
    assert reglement["success"] is False and reglement["errorReason"] == raison
    assert reglement["transaction"] == ""
    assert soldes() == ("5", "0")
    assert registre.lire(LOCAL)["reglees"] == []


def test_autorisation_presentee_deux_fois(poche, comptes):
    # Contre-épreuve de SPEC § 9 : une autorisation présentée deux fois n'est réglée qu'une fois.
    acheteur, vendeur = comptes
    paiement = autoriser(acheteur, exigences(vendeur))
    assert poche.post("/settle", json=corps(paiement)).json()["success"] is True

    deuxieme = poche.post("/settle", json=corps(paiement)).json()

    assert deuxieme["success"] is False and deuxieme["errorReason"] == "invalid_exact_evm_nonce_already_used"
    assert poche.post("/verify", json=corps(paiement)).json()["invalidReason"] == "invalid_exact_evm_nonce_already_used"
    assert soldes() == ("4.99", "0.01")
    assert len(registre.lire(LOCAL)["reglees"]) == 1


def test_deux_reglements_au_meme_instant(comptes):
    acheteur, vendeur = comptes
    paiement = autoriser(acheteur, exigences(vendeur))

    with serveurs.EnFond(facilitator.application()) as service:
        def regler(_):
            return httpx.post(f"{service.url}/settle", json=corps(paiement), timeout=30).json()["success"]

        with ThreadPoolExecutor(4) as fils:
            resultats = list(fils.map(regler, range(4)))

    assert sorted(resultats) == [False, False, False, True]
    assert soldes() == ("4.99", "0.01")


def test_le_contrat_verifie_aussi_la_signature(comptes):
    """Le registre ne bouge que sur une signature du payeur, même appelé sans la vérification de la bibliothèque."""
    acheteur, vendeur = comptes
    paiement, _ = refuser(comptes, "signature d'un autre")
    autorisation = paiement.payload["authorization"]
    signature = bytes.fromhex(paiement.payload["signature"].removeprefix("0x"))
    arguments = (autorisation["from"], autorisation["to"], int(autorisation["value"]), 0,
                 int(autorisation["validBefore"]), bytes.fromhex(autorisation["nonce"][2:]), signature)
    with pytest.raises(facilitator.Refus, match="invalid signature"):
        facilitator.SignataireRegistre().write_contract(LOCAL.jeton, [], "transferWithAuthorization", *arguments)
    assert soldes() == ("5", "0")


def test_montant_ou_destinataire_falsifies(poche, comptes):
    acheteur, vendeur = comptes
    paiement = autoriser(acheteur, exigences(vendeur))
    plus_cher = corps(paiement)
    plus_cher["paymentRequirements"]["amount"] = "20000"
    assert poche.post("/verify", json=plus_cher).json()["invalidReason"] == \
        "invalid_exact_evm_payload_authorization_value_mismatch"
    ailleurs = corps(paiement)
    ailleurs["paymentRequirements"]["payTo"] = Account.create().address
    assert poche.post("/verify", json=ailleurs).json()["invalidReason"] == "invalid_exact_evm_payload_recipient_mismatch"


def test_demande_mal_formee(poche):
    assert poche.post("/verify", json={"paymentPayload": {}, "paymentRequirements": {}}).status_code == 400


# --- Sur la machine seulement ----------------------------------------------------------


@pytest.mark.parametrize("url", [
    "http://0.0.0.0:4022", "http://192.168.1.20:4022", "https://127.0.0.1:4022", "http://127.0.0.1", "http://localhost:4022",
])
def test_n_ecoute_que_sur_127_0_0_1(url):
    with pytest.raises(ValueError, match="n'écoute que sur la machine"):
        facilitator.adresse_d_ecoute(url)
    assert facilitator.adresse_d_ecoute("http://127.0.0.1:4022") == ("127.0.0.1", 4022)


def test_service_en_fond_rend_son_port(portefeuilles_dotes):
    with serveurs.EnFond(facilitator.application()) as service:
        assert service.prise.getsockname()[0] == "127.0.0.1"
        reponse = httpx.get(f"{service.url}/supported", timeout=10)
        assert reponse.json()["kinds"][0]["network"] == "eip155:402402"
        port = service.port
    assert not service.fil.is_alive()
    # Le port est libre de nouveau : rien n'est resté derrière.
    with socket.socket() as prise:
        prise.bind(("127.0.0.1", port))


def test_commande_facilitator_port_pris(monkeypatch, capsys):
    with socket.socket() as occupe:
        occupe.bind(("127.0.0.1", 0))
        occupe.listen(1)
        port = occupe.getsockname()[1]
        vrais = reglages.lire()
        monkeypatch.setattr(reglages, "lire", lambda *_: reglages.Reglages(
            reseau=LOCAL, facilitator=f"http://127.0.0.1:{port}", prix=vrais.prix, port_vendeur=vrais.port_vendeur,
        ))
        assert cli.main(["facilitator"]) == 1
    assert capsys.readouterr().out.startswith(f"Le port {port} est déjà pris sur cette machine")


def test_commande_facilitator(monkeypatch, capsys):
    """La commande sert l'application du facilitator, sur le port de reglages.toml, jusqu'à Ctrl+C."""
    vus = []
    monkeypatch.setattr(serveurs, "servir", lambda app, port, detail: vus.append((app.title, port)))
    assert cli.main(["facilitator"]) == 0
    assert vus == [("Facilitator de poche", 4022)]
    sortie = capsys.readouterr().out
    assert "Facilitator de poche du réseau local, à l'écoute sur http://127.0.0.1:4022." in sortie
    assert sortie.strip().splitlines()[-1] == "Facilitator arrêté."


def test_registre_ecrit_d_un_coup(comptes, monkeypatch):
    """Une écriture interrompue laisse le registre tel qu'il était."""
    avant = registre.fichier().read_text(encoding="utf-8")

    def panne(*_):
        raise OSError("disque plein, simulé")

    monkeypatch.setattr(registre.os, "replace", panne)
    with pytest.raises(OSError):
        portefeuilles.doter("acheteur", "1", LOCAL)
    assert registre.fichier().read_text(encoding="utf-8") == avant
    assert json.loads(avant)["soldes"]
    assert [f.name for f in registre.dossier().iterdir()] == ["registre.json"]  # ni copie provisoire, ni verrou
