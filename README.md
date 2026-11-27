# Agentic Payments

Ce dépôt est le kit de démarrage de la semaine Agentic Payments, à l'EFREI : le socle commun sur lequel chaque équipe fait aboutir des paiements entre un acheteur et un vendeur, sur un réseau local puis sur un réseau de test, sans aucun fonds réel. Le kit fournit une commande unique, un contrôle de l'installation, des clés rangées hors du dépôt et des traces qu'il écrit seul.

## Démarrer

Il faut deux outils sur la machine : git et uv. Clone le dépôt dans ton dossier personnel, hors d'un dossier synchronisé (OneDrive, iCloud), puis, depuis le dossier du dépôt :

```
uv run kit installer
uv run kit portefeuille creer acheteur
uv run kit portefeuille creer vendeur
uv run kit portefeuille doter acheteur 5 --reseau local
uv run kit controle
uv run kit essai
```

`installer` télécharge la bonne version de Python et les dépendances du kit. Il ne demande rien, et se relance sans risque. Les trois commandes `portefeuille` créent tes deux portefeuilles de test et dotent l'acheteur de 5 jetons sur le réseau local (voir plus bas). `controle` vérifie l'installation point par point ; chaque ligne en échec dit quoi faire, et la dernière ligne est `RÉUSSITE` ou `ÉCHEC`. Avec `--hors-ligne`, il ne sort pas de la machine. `essai` joue un paiement entier, de l'acheteur au vendeur, et finit par `RÉUSSITE` ou par `ÉCHEC` et sa cause.

`uv run kit` seul affiche la liste des commandes. Chaque commande rend le code 0 quand tout va bien, 1 sinon ; `--detail` montre le détail d'une erreur inattendue. Tout passe par `uv run` : pas d'environnement virtuel à activer, pas de `pip`.

Les autres commandes :

- `uv run kit portefeuille adresse <rôle>` affiche l'adresse du portefeuille `acheteur` ou `vendeur` ; `uv run kit portefeuille solde <rôle>` son solde.
- `uv run kit facilitator` lance le facilitator de poche du réseau local, et `uv run kit vendeur` le vendeur de ton équipe, chacun dans son terminal, jusqu'à Ctrl+C. `uv run kit payer http://127.0.0.1:4021/proverbe` demande alors la route payante du vendeur, la paie, et affiche la réponse et le reçu. `essai` fait les trois d'un coup, puis arrête ce qu'il a lancé.
- `uv run kit cle` enregistre ou remplace la clé du modèle. Colle-la dans le terminal : rien ne s'affiche, c'est normal. Elle se range dans ton dossier personnel (`.agentic-paiements/cle`), hors du dépôt : elle ne peut pas partir dans un commit. Aucune commande n'en a besoin pour l'instant.
- `uv run kit pousser` envoie tes traces vers le dépôt de ton équipe (voir plus bas).

`--reseau <nom>` choisit le réseau d'une commande ; sans lui, c'est celui de `equipe/reglages.toml`. Pour l'instant, le kit ne connaît qu'un réseau, `local`, et refuse tout autre nom.

Les tests du kit se lancent par `uv run pytest`. Ils ne touchent pas au réseau.

Pas de git sur ta machine ? Télécharge l'archive ZIP du dépôt : le kit tourne aussi depuis un dossier qui n'est pas un dépôt git.

## Ton portefeuille de test

Un portefeuille, c'est une clé privée et l'adresse qui en découle. La clé signe les autorisations de paiement : qui l'a peut dépenser ce que le portefeuille contient. L'adresse, elle, est publique : elle se donne à qui doit te payer, se colle dans un message, s'écrit dans un fichier. Elle commence par `0x`, suivie de quarante chiffres et lettres de `a` à `f`.

`uv run kit portefeuille creer <rôle>` tire une clé au hasard sur ta machine et affiche l'adresse. La clé se range dans ton dossier personnel, dans `.agentic-paiements/portefeuilles/`, hors du dépôt : même un `git add .` ne peut pas l'emporter dans un commit. Le kit ne l'affiche jamais, ne l'écrit dans aucune trace, et n'écrase jamais un portefeuille existant. `uv run kit controle` vérifie qu'elle n'est recopiée dans aucun fichier du dépôt.

Elle est rangée en clair, lisible de ton seul compte. C'est un choix de simplicité, qui ne vaut que parce que ces jetons n'ont aucune valeur : un portefeuille qui garderait de vrais fonds se protège autrement.

Pour la même raison, aucune commande n'importe une clé existante. N'apporte jamais ici un portefeuille personnel, ni sa clé, ni sa phrase de récupération : ce que tu écris dans ce dépôt peut finir dans un commit, et un portefeuille personnel n'a rien à faire dans un kit de test. Les deux portefeuilles du kit suffisent.

## Le réseau local

Le réseau local est le réseau de poche du kit : il tient sur ta machine et ne demande aucune connexion. Son jeton, `LOCAL`, a six décimales comme l'USDC. Il se présente au protocole x402 sous l'identifiant `eip155:402402`, qu'aucun réseau public ne porte : une autorisation signée pour lui ne vaut nulle part ailleurs.

Le facilitator de poche y tient le rôle du facilitator public. Il vérifie l'autorisation signée avec la bibliothèque x402, comme sur un réseau de test : même signature, mêmes contrôles, mêmes refus. Puis il la règle en écrivant dans `local/registre.json` au lieu d'une chaîne. Ce fichier se lit : les soldes par adresse, en jetons, et les autorisations déjà réglées. Supprime-le pour repartir de zéro, puis dote de nouveau l'acheteur. Il n'est jamais versionné.

Le prix de la route payante, le port du vendeur et l'adresse du facilitator sont dans `equipe/reglages.toml` : en changer ne demande aucune ligne de code. Au-delà d'un dollar par paiement, l'acheteur refuse de payer : c'est le plafond que la bibliothèque x402 pose par défaut, et le kit n'y touche pas.

## Ce que le kit enregistre

Le kit garde une trace de ses exécutions, seul, sans que tu aies à y penser. Tout s'écrit dans le dossier `traces/` de ton dépôt. Le kit n'envoie ces traces nulle part : elles partent avec le reste de ton travail, à chaque `git push` ou `uv run kit pousser`.

**Deux commandes écrivent une trace** : `uv run kit payer` et `uv run kit essai`, une par exécution, dans `traces/paiements/`. Les autres n'en écrivent pas : ni `installer`, ni `controle`, ni `portefeuille`, ni `facilitator`, ni `vendeur`, ni `cle`, ni `pousser`. Le contrôle joue un essai, mais sur une copie du registre, sans rien dépenser et sans trace.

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

**Une trace de paiement** porte ces champs communs, puis `evenements` : la liste des étapes de l'appel. Un appel qui aboutit en compte trois : `request`, la demande qui reçoit le 402 et le prix ; `payment`, la demande payée et ce que le protocole répond du règlement ; `delivery`, ce qui a été livré. Le kit les lit lui-même sur les échanges HTTP de l'acheteur. Chaque événement a les mêmes champs, aux noms anglais : c'est un format d'échange, que d'autres outils que le kit savent lire. Un champ sans objet pour un événement vaut `""`, ou `null` pour un nombre.

| Champ | Contenu |
|---|---|
| `ts` | l'instant de l'étape, en UTC, à la milliseconde |
| `event` | `request`, `payment` ou `delivery` |
| `call_id` | l'identifiant de l'appel, tiré au hasard par l'acheteur et transmis au vendeur dans l'en-tête `X-Call-Id` |
| `agent_id` | l'identifiant de ton équipe et le rôle, par exemple `accueil/acheteur` ; jamais un nom |
| `payer`, `payee` | l'adresse qui paie, l'adresse qui reçoit |
| `resource` | l'adresse de la ressource demandée |
| `scheme` | le schéma de paiement du protocole : `exact` |
| `network` | l'identifiant du réseau, par exemple `eip155:402402` |
| `asset`, `amount` | le jeton et le montant, en unités lisibles : `LOCAL`, `0.01` |
| `payment_status` | l'état du paiement, dans les termes du protocole : `payment_required` pour le 402, `success` pour un paiement réglé, sinon la raison du refus, telle que `invalid_exact_evm_insufficient_balance` |
| `tx_hash` | la transaction de règlement ; sur le réseau local, l'identifiant que le registre lui donne |
| `http_status` | le code HTTP de la réponse |
| `delivery` | pour la livraison : `delivered`, `timeout` ou `error` |
| `latency_ms` | la durée de l'échange HTTP de l'étape, en millisecondes ; pour la livraison, la durée de l'appel entier |
| `response_sha256` | l'empreinte de la réponse livrée, pas la réponse elle-même |
| `detail` | une précision : la raison d'un refus, une erreur |

Ni la clé de ton portefeuille, ni la signature de l'autorisation, ni l'en-tête qui la porte n'entrent dans une trace. Les adresses des portefeuilles de test, si : un journal de paiements sans adresses ne prouverait rien, et une adresse ne porte aucun nom.

**L'état de ton travail.** Une copie des fichiers de `equipe/` qui font ton travail (la liste est dans `SPEC.md`, § 7.1), dans `traces/etats/<empreinte>/`. L'empreinte résume le contenu de ces fichiers : tant qu'ils ne changent pas, rien n'est recopié. Chaque version de ton travail est ainsi gardée, que tu aies fait un commit ou non.

**Rien qui porte un nom, aucun secret.** Aucune trace ne contient ton nom d'utilisateur, le nom de ta machine, l'auteur des commits, ni rien qui te reconnaisse d'une exécution à l'autre. Avant toute écriture, le kit remplace le chemin de ton dossier personnel par `~`, ton nom d'utilisateur par `<utilisateur>`, et tout ce qui a la forme d'une clé par `<clé>`.

Une limite : le texte libre. Ce que tu écris dans ton code est recopié tel quel, et aucune machine ne sait y reconnaître un prénom. La règle est donc simple : on signe en équipe, jamais d'un prénom. L'historique git, lui, porte l'auteur de chaque commit ; il appartient aux membres de l'équipe et n'entre pas dans les traces.

**Jusqu'à l'animateur.** `uv run kit controle` signale les traces pas encore poussées, sans jamais échouer pour cela. `uv run kit pousser` les envoie en une commande : il enregistre `traces/` seul dans un commit, récupère le travail des coéquipiers, puis pousse, et recommence si un coéquipier a poussé entre-temps. Il ne force jamais, et ne touche à aucun autre fichier.

**À quoi cela sert.** Pendant la semaine, à retrouver une erreur sans avoir pensé à faire une capture, et à comparer ton travail d'un jour à l'autre. L'animateur collecte, dans chaque dépôt d'équipe, `traces/`, `JOURNAL.md` (une phrase par jour, signée de l'équipe) et `equipe.toml`, pour documenter le travail de l'équipe, sans nom d'étudiant. Ne supprime pas `traces/` : pousse-le avec le reste.

## Ensuite

Ce qui arrive ensuite dans le kit est décrit dans `SPEC.md`, § 10.
