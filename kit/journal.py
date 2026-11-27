"""Le journal d'un appel payant : les événements de SPEC § 7.1, lus sur le fil.

Pendant que payer(url) tourne, le kit écoute les échanges HTTP de l'acheteur,
sans que l'équipe ait à y penser : il se glisse dans le transport de la
bibliothèque httpx, pour le seul fil d'exécution de l'acheteur, le temps de
l'appel. De ce qui passe, il tire les événements :

- request : la demande, et le 402 qui dit le prix ;
- payment : la demande payée, et ce que le protocole répond du règlement ;
- delivery : ce qui a été livré, ou pas.

L'en-tête PAYMENT-SIGNATURE porte la signature de l'autorisation, un secret :
le kit y lit le payeur et l'autorisation acceptée, puis l'oublie. Il retient
seulement la signature et ses deux moitiés r et s, pour les retirer de tout
texte qu'il écrit ou affiche : un facilitator peut les renvoyer dans un
message d'erreur.

Les noms des champs et leurs valeurs sont en anglais : c'est un format
d'échange, que d'autres outils que le kit savent lire.
"""

import hashlib
import re
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import httpx

from kit import traces

# La trace d'un kit payer ou d'un kit essai : les champs communs, puis les événements.
PAIEMENT = traces.Sorte("paiements", 1, ("evenements",))

# Les champs d'un événement, dans l'ordre de SPEC § 7.1.
CHAMPS = (
    "ts", "event", "call_id", "agent_id", "payer", "payee", "resource", "scheme", "network",
    "asset", "amount", "payment_status", "tx_hash", "http_status", "delivery", "latency_ms",
    "response_sha256", "detail",
)
NOMBRES = ("http_status", "latency_ms")  # sans objet, ils valent null ; un texte sans objet vaut ""

EN_TETE_APPEL = "x-call-id"


@dataclass
class Echange:
    """Une demande HTTP de l'acheteur et sa réponse, sans la signature."""

    debut: datetime
    url: str
    call_id: str
    autorisation: dict | None = None  # payer, nonce, accepted : ce que portait PAYMENT-SIGNATURE
    statut: int | None = None
    exige: dict | None = None  # le PAYMENT-REQUIRED du vendeur
    regle: dict | None = None  # le PAYMENT-RESPONSE du vendeur : success, errorReason, transaction
    empreinte: str = ""
    duree_ms: int = 0
    erreur: str = ""
    delai_depasse: bool = False


@dataclass
class Ecoute:
    echanges: list = field(default_factory=list)
    a_taire: set = field(default_factory=set)

    def taire(self, texte):
        """texte sans la signature, ni ses moitiés, quelle que soit la casse."""
        for secret in sorted(self.a_taire, key=len, reverse=True):
            texte = re.sub(re.escape(secret), "<signature>", texte, flags=re.IGNORECASE)
        return texte

    def ouvrir(self, demande):
        echange = Echange(debut=maintenant(), url=str(demande.url), call_id=demande.headers.get(EN_TETE_APPEL, ""))
        signature = demande.headers.get("payment-signature")
        if signature:
            from x402.http.utils import decode_payment_signature_header

            try:
                paiement = decode_payment_signature_header(signature)
                brute = str(paiement.payload.get("signature") or "").removeprefix("0x")
                self.a_taire |= {s for s in (brute, brute[:64], brute[64:128]) if len(s) >= 32}
                echange.autorisation = {
                    "payer": paiement.payload.get("authorization", {}).get("from", ""),
                    "nonce": paiement.payload.get("authorization", {}).get("nonce", ""),
                    "accepted": paiement.accepted.model_dump(by_alias=True),
                }
            except Exception:
                echange.autorisation = {}  # un en-tête illisible : on sait qu'un paiement a été tenté, sans plus
        self.echanges.append(echange)
        return echange


def maintenant():
    return datetime.now(timezone.utc)


def lire_en_tetes(reponse):
    """Le PAYMENT-REQUIRED et le PAYMENT-RESPONSE d'une réponse, décodés ; None s'ils manquent."""
    from x402.http.utils import decode_payment_required_header, decode_payment_response_header

    exige = regle = None
    try:
        if reponse.headers.get("payment-required"):
            requis = decode_payment_required_header(reponse.headers["payment-required"])
            exige = {"error": requis.error or "", "accepts": [a.model_dump(by_alias=True) for a in requis.accepts]}
    except Exception:
        pass
    try:
        if reponse.headers.get("payment-response"):
            reglement = decode_payment_response_header(reponse.headers["payment-response"])
            # Jamais errorMessage : un facilitator y recopie parfois la signature.
            regle = {"success": reglement.success, "errorReason": reglement.error_reason or "",
                     "transaction": reglement.transaction or ""}
    except Exception:
        pass
    return exige, regle


@contextmanager
def ecouter():
    """with ecouter() as ecoute : … ; ecoute.echanges reçoit chaque échange HTTP de ce fil d'exécution."""
    ecoute = Ecoute()
    fil = threading.get_ident()
    original = httpx.HTTPTransport.handle_request

    def espion(transport, demande):
        if threading.get_ident() != fil:
            return original(transport, demande)  # le vendeur ou le facilitator, pas l'acheteur
        echange, chrono = ecoute.ouvrir(demande), time.monotonic()
        try:
            reponse = original(transport, demande)
            corps = b"".join(reponse.iter_raw())  # lu ici pour en prendre l'empreinte, puis rendu tel quel
        except Exception as erreur:
            echange.duree_ms = round((time.monotonic() - chrono) * 1000)
            echange.erreur = f"{type(erreur).__name__} : {erreur}"
            echange.delai_depasse = isinstance(erreur, httpx.TimeoutException)
            raise
        echange.duree_ms = round((time.monotonic() - chrono) * 1000)
        echange.statut = reponse.status_code
        echange.exige, echange.regle = lire_en_tetes(reponse)
        echange.empreinte = hashlib.sha256(corps).hexdigest()
        return httpx.Response(reponse.status_code, headers=reponse.headers, content=corps, extensions=reponse.extensions)

    httpx.HTTPTransport.handle_request = espion
    try:
        yield ecoute
    finally:
        httpx.HTTPTransport.handle_request = original


# --- Les événements ------------------------------------------------------------


def lisible(exigence):
    """(jeton, montant) en unités lisibles : « LOCAL », « 0.01 ». Le jeton inconnu garde son adresse."""
    from x402.mechanisms.evm import find_default_asset

    from kit import registre

    jeton = find_default_asset(exigence.get("asset", ""), exigence.get("network", ""))
    if jeton is None:
        return exigence.get("asset", ""), exigence.get("amount", "")
    return jeton["symbol"], registre.en_texte(int(exigence["amount"]), jeton["decimals"])


def evenement(nom, quand, **champs):
    sortie = {nom_champ: None if nom_champ in NOMBRES else "" for nom_champ in CHAMPS}
    sortie.update(champs, event=nom, ts=f"{quand:%Y-%m-%dT%H:%M:%S}.{quand.microsecond // 1000:03d}Z")
    return sortie


def evenements(ecoute, resultat, agent_id):
    """Les événements de l'appel, d'après les échanges écoutés et le résultat de payer(url)."""
    echanges = ecoute.echanges
    motif = str((resultat or {}).get("motif") or "")
    if not echanges:
        # Rien n'est parti : un portefeuille absent, un fichier de equipe/ qui ne se charge pas…
        return [sans_signature(evenement("delivery", maintenant(), agent_id=agent_id, delivery="error", detail=motif), ecoute)]
    premier, dernier = echanges[0], echanges[-1]
    paye = next((e for e in echanges if e.autorisation is not None), None)
    exigence = (paye.autorisation or {}).get("accepted") if paye else None
    if exigence is None and premier.exige and premier.exige["accepts"]:
        exigence = premier.exige["accepts"][0]
    commun = {"call_id": premier.call_id, "agent_id": agent_id, "resource": premier.url}
    if exigence:
        jeton, montant = lisible(exigence)
        commun.update(payee=exigence.get("payTo", ""), scheme=exigence.get("scheme", ""),
                      network=exigence.get("network", ""), asset=jeton, amount=montant)
    if paye and paye.autorisation:
        commun["payer"] = paye.autorisation.get("payer", "")

    sortie = [evenement(
        "request", premier.debut, **commun, http_status=premier.statut, latency_ms=premier.duree_ms,
        payment_status="payment_required" if premier.statut == 402 else "",
    )]
    if paye:
        regle = paye.regle or {}
        if regle.get("success"):
            etat = "success"
        else:
            etat = regle.get("errorReason") or (paye.exige or {}).get("error", "")
        sortie.append(evenement(
            "payment", paye.debut, **commun, http_status=paye.statut, latency_ms=paye.duree_ms,
            payment_status=etat, tx_hash=regle.get("transaction", ""),
            detail="" if regle.get("success") else (motif or paye.erreur),
        ))
    livre = dernier.statut is not None and 200 <= dernier.statut < 300
    fin = dernier.debut + timedelta(milliseconds=dernier.duree_ms)
    sortie.append(evenement(
        "delivery", fin, **commun, http_status=dernier.statut,
        latency_ms=round((fin - premier.debut).total_seconds() * 1000),
        delivery="delivered" if livre else ("timeout" if dernier.delai_depasse else "error"),
        response_sha256=dernier.empreinte if livre else "", detail="" if livre else (motif or dernier.erreur),
    ))
    return [sans_signature(e, ecoute) for e in sortie]


def sans_signature(evenement_brut, ecoute):
    """L'événement, chaque texte sans la signature."""
    return {nom: ecoute.taire(valeur) if isinstance(valeur, str) else valeur for nom, valeur in evenement_brut.items()}
