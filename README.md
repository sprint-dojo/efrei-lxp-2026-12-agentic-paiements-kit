# Agentic Payments

Ce dépôt est le kit de démarrage de la semaine Agentic Payments, à l'EFREI : le socle commun sur lequel chaque équipe fait aboutir des paiements entre un acheteur et un vendeur, sur un réseau local puis sur un réseau de test, sans aucun fonds réel. Le kit fournit une commande unique, un contrôle de l'installation, des clés rangées hors du dépôt et des traces qu'il écrit seul.

## Démarrer

Il faut deux outils sur la machine : git et uv. Clone le dépôt dans ton dossier personnel, hors d'un dossier synchronisé (OneDrive, iCloud), puis, depuis le dossier du dépôt :

```
uv run kit installer
uv run kit controle
```

`installer` télécharge la bonne version de Python et les dépendances du kit. Il ne demande rien, et se relance sans risque. `controle` vérifie l'installation point par point ; chaque ligne en échec dit quoi faire, et la dernière ligne est `RÉUSSITE` ou `ÉCHEC`. Avec `--hors-ligne`, il ne sort pas de la machine.

`uv run kit` seul affiche la liste des commandes. Chaque commande rend le code 0 quand tout va bien, 1 sinon ; `--detail` montre le détail d'une erreur inattendue. Tout passe par `uv run` : pas d'environnement virtuel à activer, pas de `pip`.

Deux autres commandes :

- `uv run kit cle` enregistre ou remplace la clé du modèle. Colle-la dans le terminal : rien ne s'affiche, c'est normal. Elle se range dans ton dossier personnel (`.agentic-paiements/cle`), hors du dépôt : elle ne peut pas partir dans un commit. Aucune commande n'en a besoin pour l'instant.
- `uv run kit pousser` envoie tes traces vers le dépôt de ton équipe (voir plus bas).

Les tests du kit se lancent par `uv run pytest`. Ils ne touchent pas au réseau.

Pas de git sur ta machine ? Télécharge l'archive ZIP du dépôt : le kit tourne aussi depuis un dossier qui n'est pas un dépôt git.

## Ce que le kit enregistre

Le kit garde une trace de ses exécutions, seul, sans que tu aies à y penser. Tout s'écrit dans le dossier `traces/` de ton dépôt. Le kit n'envoie ces traces nulle part : elles partent avec le reste de ton travail, à chaque `git push` ou `uv run kit pousser`.

**Aujourd'hui, aucune commande n'écrit de trace** : ni `installer`, ni `controle`, ni `cle`, ni `pousser`. Les commandes qui en écriront sont nommées dans `SPEC.md`, § 7.1, avec la liste de leurs champs. Ce qui suit vaut pour toutes.

**Une trace par exécution.** Un fichier JSON dans un sous-dossier de `traces/`, rangé par jour, nommé par l'heure (en temps universel, UTC) et un suffixe tiré au hasard. Aucun fichier commun : plusieurs machines poussent leurs traces sans se gêner. La trace s'écrit même quand l'exécution échoue ou que tu l'interromps. Ses champs forment une liste fermée, et toute trace porte au moins ceux-ci :

| Champ | Contenu |
|---|---|
| `format` | la version du format de la trace |
| `horodatage` | la date et l'heure de l'exécution, en UTC |
| `equipe` | l'identifiant de `equipe.toml` |
| `etat` | l'empreinte de l'état de ton travail (voir plus bas) |
| `commit` | le commit git en cours ; vide hors d'un dépôt git |
| `duree_s` | la durée de l'exécution, en secondes |
| `erreur` | l'erreur, s'il y en a eu une |

**L'état de ton travail.** Une copie des fichiers de `equipe/` qui font ton travail (la liste est dans `SPEC.md`, § 7.1), dans `traces/etats/<empreinte>/`. L'empreinte résume le contenu de ces fichiers : tant qu'ils ne changent pas, rien n'est recopié. Chaque version de ton travail est ainsi gardée, que tu aies fait un commit ou non.

**Rien qui porte un nom, aucun secret.** Aucune trace ne contient ton nom d'utilisateur, le nom de ta machine, l'auteur des commits, ni rien qui te reconnaisse d'une exécution à l'autre. Avant toute écriture, le kit remplace le chemin de ton dossier personnel par `~`, ton nom d'utilisateur par `<utilisateur>`, et tout ce qui a la forme d'une clé par `<clé>`.

Une limite : le texte libre. Ce que tu écris dans ton code est recopié tel quel, et aucune machine ne sait y reconnaître un prénom. La règle est donc simple : on signe en équipe, jamais d'un prénom. L'historique git, lui, porte l'auteur de chaque commit ; il appartient aux membres de l'équipe et n'entre pas dans les traces.

**Jusqu'à l'animateur.** `uv run kit controle` signale les traces pas encore poussées, sans jamais échouer pour cela. `uv run kit pousser` les envoie en une commande : il enregistre `traces/` seul dans un commit, récupère le travail des coéquipiers, puis pousse, et recommence si un coéquipier a poussé entre-temps. Il ne force jamais, et ne touche à aucun autre fichier.

**À quoi cela sert.** Pendant la semaine, à retrouver une erreur sans avoir pensé à faire une capture, et à comparer ton travail d'un jour à l'autre. L'animateur collecte, dans chaque dépôt d'équipe, `traces/`, `JOURNAL.md` (une phrase par jour, signée de l'équipe) et `equipe.toml`, pour documenter le travail de l'équipe, sans nom d'étudiant. Ne supprime pas `traces/` : pousse-le avec le reste.

## Ensuite

Ce qui arrive ensuite dans le kit est décrit dans `SPEC.md`, § 10.
