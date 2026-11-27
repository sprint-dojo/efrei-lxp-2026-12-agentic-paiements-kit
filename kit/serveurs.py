"""Lancer un service web du kit sur la machine seulement : 127.0.0.1, jamais une autre adresse.

Deux façons :
- servir(app, port) : au premier plan, jusqu'à Ctrl+C. C'est ce que font
  uv run kit facilitator et uv run kit vendeur ;
- with EnFond(app) as service : dans un fil d'exécution du même programme, le
  temps du bloc with. C'est ce que fait l'essai. Rien ne survit au programme,
  et le port est rendu en sortie du bloc.
"""

import os
import socket
import threading
import time

HOTE = "127.0.0.1"


class PortPris(OSError):
    """Le port demandé est déjà pris sur la machine."""


def ouvrir(port):
    """Une prise d'écoute sur 127.0.0.1 ; port 0 : un port libre, choisi par le système."""
    prise = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name == "posix":
        # Sous macOS et Linux, un port qu'on vient de quitter reste réservé une
        # minute : sans cette option, relancer le vendeur aussitôt échouerait.
        # Sous Windows, elle permettrait à un autre programme de prendre le port.
        prise.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        prise.bind((HOTE, port))
    except OSError:
        prise.close()
        raise PortPris(
            f"le port {port} est déjà pris sur cette machine, sans doute par une commande du kit lancée dans "
            "un autre terminal. Arrête-la (Ctrl+C), ou change ce port dans equipe/reglages.toml."
        ) from None
    prise.listen(128)
    return prise


def configuration(app, detail):
    import uvicorn

    # Sans --detail, une erreur dans le code du service n'affiche pas de trace
    # Python : le client reçoit un code 500, et le kit dit quoi faire.
    return uvicorn.Config(
        app, log_level="error" if detail else "critical", access_log=False, lifespan="off", ws="none",
    )


def servir(app, port, detail=False):
    """Sert app sur 127.0.0.1:port jusqu'à Ctrl+C."""
    import uvicorn

    prise = ouvrir(port)
    try:
        uvicorn.Server(configuration(app, detail)).run(sockets=[prise])
    finally:
        prise.close()


class EnFond:
    """Un service web dans un fil d'exécution, le temps d'un bloc with."""

    def __init__(self, app, port=0, detail=False):
        import uvicorn

        self.prise = ouvrir(port)
        self.port = self.prise.getsockname()[1]
        self.url = f"http://{HOTE}:{self.port}"
        self.serveur = uvicorn.Server(configuration(app, detail))
        self.fil = threading.Thread(target=self.serveur.run, kwargs={"sockets": [self.prise]}, daemon=True)

    def __enter__(self):
        self.fil.start()
        limite = time.monotonic() + 15
        while not self.serveur.started:
            if not self.fil.is_alive() or time.monotonic() > limite:
                self.__exit__(None, None, None)
                raise RuntimeError(f"le service web n'a pas démarré sur {self.url}.")
            time.sleep(0.01)
        return self

    def __exit__(self, *_):
        self.serveur.should_exit = True
        if self.fil.is_alive():
            self.fil.join(timeout=15)
        self.prise.close()
