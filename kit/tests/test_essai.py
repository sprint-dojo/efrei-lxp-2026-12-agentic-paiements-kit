"""La boucle locale de bout en bout : essai, payer, vendeur, et les traces de paiement.

Les commandes tournent dans une copie du kit, sous un dossier temporaire : les
traces s'écrivent dans la copie, jamais dans traces/ du dépôt. Le registre et
les portefeuilles sont ceux du test (conftest.py).
"""

import json
import re
import socket
import threading

import pytest
from x402.http.x402_http_client_base import x402HTTPClientBase
from x402.mechanisms.evm import EthAccountSigner

from kit import RACINE, achat, chargeur, cli, essai, facilitator, journal, portefeuilles, registre, reglages, serveurs
from kit.reseaux import LOCAL

from conftest import copier_kit, lancer_kit

# Les champs d'un événement, recopiés de SPEC § 7.1 : un champ ajouté dans le
# code sans passer par la spec fait échouer test_schema_des_evenements.
CHAMPS_DE_LA_SPEC = (
    "ts", "event", "call_id", "agent_id", "payer", "payee", "resource", "scheme", "network", "asset", "amount",
    "payment_status", "tx_hash", "http_status", "delivery", "latency_ms", "response_sha256", "detail",
)


@pytest.fixture
def copie(tmp_path):
    return copier_kit(tmp_path / "copie")


def traces_de_paiement(racine):
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted((racine / "traces" / "paiements").rglob("*.json"))]


def lignes(sortie):
    return sortie.strip().splitlines()


def soldes():
    return portefeuilles.solde("acheteur", LOCAL), portefeuilles.solde("vendeur", LOCAL)


def test_schema_des_evenements():
    assert journal.CHAMPS == CHAMPS_DE_LA_SPEC
    assert journal.PAIEMENT.dossier == "paiements"
    assert journal.PAIEMENT.champs == ("format", "horodatage", "equipe", "etat", "commit", "evenements", "duree_s", "erreur")


def test_essai_de_bout_en_bout(copie, portefeuilles_dotes):
    code, sortie = lancer_kit(copie, "essai", "--reseau", "local")

    assert code == 0, sortie
    acheteur, vendeur = portefeuilles_dotes["acheteur"], portefeuilles_dotes["vendeur"]
    attendu = [
        "Essai de la boucle de paiement, sur le réseau local",
        f"402 : GET /proverbe coûte 0.01 LOCAL, à payer à {vendeur}",
        f"paiement signé par l'acheteur {acheteur}, présenté au vendeur",
        "règlement : transaction 0x",
        "200 : livré, {\"proverbe\":",
        "soldes : acheteur 5 → 4.99, vendeur 0 → 0.01 LOCAL",
    ]
    for morceau in attendu:
        assert morceau in sortie, sortie
    assert lignes(sortie)[-1] == "RÉUSSITE"
    assert soldes() == ("4.99", "0.01")

    # Une trace de plus, valide : trois événements, au schéma de la spec.
    (trace,) = traces_de_paiement(copie)
    assert trace["format"] == 1 and trace["equipe"] == "accueil" and trace["erreur"] is None
    demande, paiement, livraison = trace["evenements"]
    assert [e["event"] for e in trace["evenements"]] == ["request", "payment", "delivery"]
    for evenement in trace["evenements"]:
        assert tuple(evenement) == CHAMPS_DE_LA_SPEC
        assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z", evenement["ts"])
        assert re.fullmatch(r"[0-9a-f]{16}", evenement["call_id"]) and evenement["call_id"] == demande["call_id"]
        assert evenement["agent_id"] == "accueil/acheteur"
        assert (evenement["payer"], evenement["payee"]) == (acheteur, vendeur)
        assert evenement["resource"].endswith("/proverbe") and evenement["resource"].startswith("http://127.0.0.1:")
        assert (evenement["scheme"], evenement["network"], evenement["asset"], evenement["amount"]) == \
            ("exact", "eip155:402402", "LOCAL", "0.01")
        assert evenement["latency_ms"] >= 0
    assert (demande["http_status"], demande["payment_status"], demande["tx_hash"]) == (402, "payment_required", "")
    (regle,) = registre.lire(LOCAL)["reglees"]
    assert (paiement["http_status"], paiement["payment_status"], paiement["tx_hash"]) == (200, "success", regle["transaction"])
    assert (livraison["http_status"], livraison["delivery"]) == (200, "delivered")
    assert re.fullmatch(r"[0-9a-f]{64}", livraison["response_sha256"])
    assert demande["response_sha256"] == paiement["response_sha256"] == "" and livraison["payment_status"] == ""


def test_essai_ne_laisse_rien_derriere(copie, portefeuilles_dotes, monkeypatch):
    lances = []

    class EnFondNote(serveurs.EnFond):
        def __init__(self, *arguments, **options):
            super().__init__(*arguments, **options)
            lances.append(self)

    monkeypatch.setattr(serveurs, "EnFond", EnFondNote)
    essai.jouer(copie)

    assert len(lances) == 2  # le facilitator de poche, puis le vendeur
    for service in lances:
        assert service.url.startswith("http://127.0.0.1:")
        assert service.prise.fileno() == -1  # la prise d'écoute est fermée
        assert not service.fil.is_alive()
        serveurs.ouvrir(service.port).close()  # le port est rendu : le kit peut le reprendre aussitôt
    assert not [fil for fil in threading.enumerate() if fil.name.endswith("(run)")]
    assert reglages._facilitator_choisi is None


def test_essai_solde_insuffisant(copie, capsys):
    # Contre-épreuve de SPEC § 9 : avec un solde insuffisant, essai finit par ÉCHEC et nomme la cause.
    portefeuilles.creer("acheteur")
    portefeuilles.creer("vendeur")

    code, sortie = lancer_kit(copie, "essai")

    assert code == 1
    assert "ÉCHEC  solde insuffisant (invalid_exact_evm_insufficient_balance)" in sortie
    assert "Que faire : dote l'acheteur : uv run kit portefeuille doter acheteur 5 --reseau local" in sortie
    assert lignes(sortie)[-1] == "ÉCHEC : solde insuffisant (invalid_exact_evm_insufficient_balance)"
    assert soldes() == ("0", "0")
    (trace,) = traces_de_paiement(copie)
    demande, paiement, livraison = trace["evenements"]
    assert paiement["payment_status"] == "invalid_exact_evm_insufficient_balance" and paiement["tx_hash"] == ""
    assert (livraison["delivery"], livraison["http_status"]) == ("error", 402)
    assert livraison["detail"] == "invalid_exact_evm_insufficient_balance"


def test_essai_sans_portefeuille(copie):
    code, sortie = lancer_kit(copie, "essai")
    assert code == 1
    assert lignes(sortie)[-1] == "ÉCHEC : le portefeuille acheteur n'existe pas."
    assert "Que faire : lance uv run kit portefeuille creer acheteur" in sortie


def test_le_plafond_par_defaut_tient(copie, portefeuilles_dotes):
    """Au-delà de 1 dollar, l'acheteur refuse : le kit n'a retiré aucun garde-fou de la bibliothèque."""
    reglages_toml = copie / "equipe" / "reglages.toml"
    reglages_toml.write_text(reglages_toml.read_text(encoding="utf-8").replace('prix = "$0.01"', 'prix = "$2"'),
                             encoding="utf-8")

    code, sortie = lancer_kit(copie, "essai")

    assert code == 1
    assert "402 : GET /proverbe coûte 2 LOCAL" in sortie
    assert "ÉCHEC  l'acheteur refuse de payer : " in sortie
    assert "plafond par paiement que la bibliothèque x402 pose par défaut, 1 dollar" in sortie
    assert soldes() == ("5", "0")
    (trace,) = traces_de_paiement(copie)
    assert [e["event"] for e in trace["evenements"]] == ["request", "delivery"]  # rien n'a été signé


def test_controle_joue_l_essai_sans_depenser(portefeuilles_dotes, capsys):
    avant = sorted((RACINE / "traces").rglob("*.json"))
    assert cli.main(["controle", "--hors-ligne"]) == 0
    sortie = capsys.readouterr().out
    assert "OK     essai sur le réseau local : 402, paiement réglé, 200, soldes justes (sur une copie du registre)" in sortie
    assert soldes() == ("5", "0")
    assert sorted((RACINE / "traces").rglob("*.json")) == avant  # le contrôle n'écrit pas de trace
    assert registre.fichier().parent.name == "local" and registre.fichier().parent.parent != RACINE


def test_controle_essai_sans_dotation(capsys):
    portefeuilles.creer("acheteur")
    portefeuilles.creer("vendeur")
    assert cli.main(["controle", "--hors-ligne"]) == 1
    sortie = capsys.readouterr().out
    assert "ÉCHEC  essai sur le réseau local : solde insuffisant (invalid_exact_evm_insufficient_balance)" in sortie
    assert lignes(sortie)[-1] == "ÉCHEC"


# --- payer(url) et kit payer ---------------------------------------------------------


@pytest.fixture
def vendeur_lance(portefeuilles_dotes):
    """Le facilitator de poche et le vendeur de l'équipe, lancés pour le test ; rend l'adresse du vendeur."""
    with serveurs.EnFond(facilitator.application()) as poche:
        reglages.choisir_facilitator(poche.url)
        try:
            with serveurs.EnFond(chargeur.charger("vendeur").app) as vendeur:
                yield vendeur.url
        finally:
            reglages.choisir_facilitator(None)


def test_kit_payer(copie, vendeur_lance, portefeuilles_dotes):
    code, sortie = lancer_kit(copie, "payer", f"{vendeur_lance}/proverbe")

    assert code == 0, sortie
    assert lignes(sortie)[0] == f"Achat de {vendeur_lance}/proverbe"
    assert "  Réponse : {\"proverbe\":" in sortie
    assert f"  Reçu : 0.01 LOCAL à {portefeuilles_dotes['vendeur']}, réseau eip155:402402, paiement 0x" in sortie
    assert lignes(sortie)[-1] == "RÉUSSITE : payé"
    (trace,) = traces_de_paiement(copie)
    assert [e["event"] for e in trace["evenements"]] == ["request", "payment", "delivery"]


def test_kit_payer_gratuit(copie, vendeur_lance):
    code, sortie = lancer_kit(copie, "payer", f"{vendeur_lance}/")
    assert code == 0 and lignes(sortie)[-1] == "RÉUSSITE : gratuit, rien à payer"
    (trace,) = traces_de_paiement(copie)
    demande, livraison = trace["evenements"]
    assert (demande["event"], demande["http_status"], demande["payment_status"]) == ("request", 200, "")
    assert (livraison["event"], livraison["delivery"]) == ("delivery", "delivered")
    assert soldes() == ("5", "0")


def test_kit_payer_sans_vendeur(copie, portefeuilles_dotes):
    with socket.socket() as prise:
        prise.bind(("127.0.0.1", 0))
        port = prise.getsockname()[1]  # libre, et personne n'y écoute
    code, sortie = lancer_kit(copie, "payer", f"http://127.0.0.1:{port}/proverbe")
    assert code == 1
    assert lignes(sortie)[-1] == (
        f"ÉCHEC : erreur, personne ne répond à http://127.0.0.1:{port}/proverbe (ConnectError). "
        "Lance le vendeur : uv run kit vendeur"
    )
    (trace,) = traces_de_paiement(copie)
    (evenement,) = [e for e in trace["evenements"] if e["event"] == "delivery"]
    assert evenement["delivery"] == "error" and trace["erreur"].startswith("personne ne répond")


def test_payer_avec_une_erreur_dans_le_code_de_l_equipe(copie, portefeuilles_dotes):
    (copie / "equipe" / "acheteur.py").write_text("def payer(url):\n    raise RuntimeError('oubli')\n", encoding="utf-8")
    code, sortie = lancer_kit(copie, "payer", "http://127.0.0.1:9/x")
    assert code == 1
    assert lignes(sortie)[-1] == "ÉCHEC : erreur, payer(url) a levé RuntimeError : oubli. Relance avec --detail pour voir la trace."
    assert "Traceback" not in sortie
    code, sortie = lancer_kit(copie, "payer", "http://127.0.0.1:9/x", "--detail")
    assert "Traceback" in sortie
    assert len(traces_de_paiement(copie)) == 2


def test_payer_hors_contrat(copie, portefeuilles_dotes):
    (copie / "equipe" / "acheteur.py").write_text("def payer(url):\n    return 'payé'\n", encoding="utf-8")
    code, sortie = lancer_kit(copie, "payer", "http://127.0.0.1:9/x")
    assert code == 1 and "payer(url) doit rendre un dictionnaire aux quatre champs statut, contenu, recu et motif" in sortie


def test_trace_ecrite_meme_interrompue(copie, monkeypatch):
    class Interrompu:
        def payer(self, url):
            raise KeyboardInterrupt

    monkeypatch.setattr(chargeur, "charger", lambda *_: Interrompu())
    with pytest.raises(KeyboardInterrupt):
        achat.acheter("http://127.0.0.1:9/x", copie)
    (trace,) = traces_de_paiement(copie)
    assert trace["erreur"] == "interrompu" and trace["evenements"][0]["event"] == "delivery"


def test_call_id_recu_par_le_vendeur(vendeur_lance):
    # L'acheteur tire le call_id et le joint à chacune de ses demandes au vendeur.
    with journal.ecouter() as ecoute:
        resultat = chargeur.charger("acheteur").payer(f"{vendeur_lance}/proverbe")
    assert resultat["statut"] == "paye"
    premiere, seconde = ecoute.echanges
    assert re.fullmatch(r"[0-9a-f]{16}", premiere.call_id) and seconde.call_id == premiere.call_id
    assert set(resultat) == {"statut", "contenu", "recu", "motif"}
    assert set(resultat["recu"]) == {"montant", "jeton", "reseau", "destinataire", "paiement", "transaction"}


# --- Aucun secret : comparaison exacte avec les vraies valeurs -------------------------------


def test_aucun_secret_dans_les_traces_ni_sur_la_console(copie, portefeuilles_dotes, monkeypatch, capsys):
    signatures, en_tetes = [], []
    vraie_signature = EthAccountSigner.sign_typed_data
    vrai_en_tete = x402HTTPClientBase.encode_payment_signature_header

    def signer(self, *arguments, **options):
        signatures.append(vraie_signature(self, *arguments, **options).hex())
        return bytes.fromhex(signatures[-1])

    def coder(self, paiement):
        en_tetes.append(vrai_en_tete(self, paiement))
        return en_tetes[-1]

    monkeypatch.setattr(EthAccountSigner, "sign_typed_data", signer)
    monkeypatch.setattr(x402HTTPClientBase, "encode_payment_signature_header", coder)

    essai.jouer(copie, dire=essai.afficher)

    (signature,) = signatures
    ((_, en_tete),) = [tuple(e.items())[0] for e in en_tetes]
    secrets = {signature, signature[:64], signature[64:128], en_tete}
    for role in portefeuilles.ROLES:
        cle = portefeuilles.fichier(role).read_text(encoding="utf-8").strip()
        secrets |= {cle, cle.removeprefix("0x")}
    sortie = capsys.readouterr()
    textes = {"console": sortie.out + sortie.err}
    textes |= {str(f): f.read_text(encoding="utf-8") for f in (copie / "traces").rglob("*") if f.is_file()}
    assert any("paiements" in nom for nom in textes)
    for nom, texte in textes.items():
        for secret in secrets:
            assert secret.lower() not in texte.lower(), f"un secret dans {nom}"


def test_journal_tait_la_signature():
    """Un facilitator peut recopier r et s dans son message : le journal les retire de tout texte."""
    ecoute = journal.Ecoute()
    r, s = "ab" * 32, "cd" * 32
    ecoute.a_taire |= {r + s + "1b", r, s}
    evenements = journal.evenements(ecoute, {"motif": f"reverted, args (0x{r.upper()}, 0x{s})"}, "accueil/acheteur")
    assert evenements[0]["detail"] == "reverted, args (0x<signature>, 0x<signature>)"


# --- Le vendeur ---------------------------------------------------------------------------


def test_kit_vendeur(portefeuilles_dotes, monkeypatch, capsys):
    vus = []
    monkeypatch.setattr(serveurs, "servir", lambda app, port, detail: vus.append(port))
    assert cli.main(["vendeur"]) == 0
    assert vus == [4021]
    sortie = capsys.readouterr().out
    assert "Vendeur de l'équipe, à l'écoute sur http://127.0.0.1:4021, réseau local." in sortie
    assert "Route payante : http://127.0.0.1:4021/proverbe, au prix de $0.01." in sortie
    assert "uv run kit facilitator, dans un autre terminal" in sortie


def test_kit_vendeur_sans_portefeuille(capsys):
    assert cli.main(["vendeur"]) == 1
    assert capsys.readouterr().out.strip() == (
        "Le portefeuille vendeur n'existe pas encore. Crée-le : uv run kit portefeuille creer vendeur"
    )


def test_fichiers_de_l_equipe_tiennent_sur_un_ecran():
    for nom in ("vendeur.py", "acheteur.py", "reglages.toml"):
        assert len((RACINE / "equipe" / nom).read_text(encoding="utf-8").splitlines()) <= 60, nom


def test_ce_qui_est_vendu():
    proverbes = (RACINE / "kit" / "proverbes.txt").read_text(encoding="utf-8").splitlines()
    assert 5 <= len(proverbes) <= 20 and all(proverbes)
