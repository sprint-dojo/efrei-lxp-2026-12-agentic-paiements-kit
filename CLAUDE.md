# Kit Agentic Payments : règles de travail

Ce dépôt est le kit de démarrage d'une semaine intensive à l'EFREI, du 14 au 18 décembre 2026. Des étudiants de fin de cycle ingénieur et de mastère 2, à l'aise en Python ou en JavaScript, l'installent sur leur portable personnel et construisent dessus, sur réseau de test, un système de paiement entre un acheteur et un vendeur. Le dépôt est public et le kit s'y développe directement : tout commit poussé est lu par eux, ce fichier compris, messages de commit compris.

## Deux sortes de dépôts

Ce fichier sert dans le dépôt du kit et dans les dépôts d'équipe, qui en sont des copies. `equipe.toml` dit où l'on est.

- `equipe = "accueil"` : c'est le dépôt du kit. Tout ce qui suit s'applique.
- `equipe = "equipe-N"` : c'est le dépôt d'une équipe d'étudiants, et les règles 1, 2, 6 et 7 ne s'y appliquent pas. Dans `equipe/`, `README.md` et `JOURNAL.md`, l'équipe écrit librement son travail (SPEC § 6). Elle ajoute une bibliothèque par `uv add`, une personne à la fois, et appelle les services dont son travail a besoin. Les règles 3, 4 et 5 valent toujours. Le dossier `kit/` ne se modifie pas : l'animateur le met à jour.

## Règle zéro

Lire `SPEC.md` avant toute modification. Elle fait foi. Si une demande contredit la spec ou une règle ci-dessous : s'arrêter, le signaler, ne pas improviser d'exception.

## Sept règles qui ne se négocient pas

1. **Rien qui révèle la suite.** Le dépôt ne contient ni le déroulé de la semaine, ni sujet, ni corrigé, ni rien sur ce qui se fera au-delà de ce que `SPEC.md` décrit. Ni dans le code, ni dans les tests, ni dans un commentaire, ni dans un message de commit. Il ne contient aucun code d'attaque, et un test de sécurité n'y entre qu'après relecture par Adrien.
2. **La frontière.** Rien du dépôt privé de production pédagogique n'entre ici. Ne jamais chercher, lire ou copier un fichier hors de ce dépôt, sauf ceux que le prompt nomme.
3. **Aucune donnée personnelle.** Ni nom, ni prénom, ni identifiant GitHub, ni adresse de courriel, dans aucun fichier, aucune trace, aucun test.
4. **Aucun secret.** La clé du modèle et les clés des portefeuilles vivent hors du dépôt. Elles ne sont jamais affichées, jamais journalisées, jamais écrites dans une trace. La signature d'une autorisation de paiement se traite comme un secret.
5. **Réseaux de test seulement.** Le kit ne connaît que les réseaux de la liste fermée de `SPEC.md`. Aucun identifiant de réseau principal n'apparaît dans le code.
6. **Aucune dépendance nouvelle sans accord.** Celles du verrouillage, et elles seules. La version de la bibliothèque du protocole ne monte que si le prompt le demande.
7. **Aucun appel payant et aucune requête vers un service tiers sans que le prompt le demande.** Les tests ne touchent ni au réseau, ni à un modèle, ni à un facilitator, ni à un faucet.

## Carte du dépôt

```
kit/            fourni : ligne de commande, contrôle, clé, traces, envoi des traces
kit/tests/      les tests du kit
equipe/         ce que l'équipe écrit (SPEC § 6)
traces/         écrit par le kit à chaque exécution, versionné (SPEC § 7)
local/          l'état du réseau local de cette machine ; jamais versionné
equipe.toml     identifiant de l'équipe
JOURNAL.md      journal de bord de l'équipe
README.md       les commandes, ce que le kit enregistre
SPEC.md         la spécification
```

Deux publics pour le code. `kit/` est lu par des étudiants curieux : il doit être court et clair. `equipe/` est modifié par les équipes : chaque fichier livré y tient sur un écran, sans abstraction, avec des commentaires qui disent pourquoi.

## Commandes

```
uv run kit installer      installe Python et les dépendances ; ne demande rien
uv run kit controle       RÉUSSITE (code 0) ou ÉCHEC (code 1) ; --hors-ligne ne sort pas de la machine
uv run kit cle            enregistre ou remplace la clé du modèle
uv run kit pousser        envoie les traces vers le dépôt de l'équipe
uv run pytest -q          tous les tests, hors ligne
```

Les commandes à venir sont décrites dans `SPEC.md`, § 4. Tout passe par `uv run`. On n'active jamais d'environnement virtuel, on n'appelle jamais `pip`.

## Vocabulaire

Celui de `SPEC.md`, défini en tête du fichier : vendeur, acheteur, facilitator, portefeuille, réseau de test, réseau local, reçu, trace, état. Trois rappels :

- **Facilitator** : le mot du protocole x402. On le garde tel quel, sans le traduire.
- **Réseau de test**, **réseau local** : jamais « réseau » tout court quand la différence compte. Le réseau local est le réseau de poche du kit, qui tient sur la machine.
- **Trace** : ce que le kit écrit à chaque exécution. **État** : une copie datée du travail de l'équipe.

## Écrire pour ce public

- Tout en français : code, noms, commentaires, messages. Les noms de fichiers, de dossiers, de fonctions et de variables sont en minuscules, sans accent ni espace. Les messages affichés gardent leurs accents.
- Une exception : les noms de champs et les valeurs du schéma d'événement (SPEC § 7.1) restent en anglais. C'est un format d'échange, que d'autres outils que le kit savent lire.
- Un message d'erreur dit ce qui ne va pas, puis quoi faire, en une ou deux phrases. Jamais de trace d'exécution Python brute devant un étudiant, sauf avec `--detail`.
- Pas d'emoji, pas de couleur indispensable à la lecture.
- Les codes de sortie comptent : 0 pour une réussite, 1 pour un échec. Les commandes de vérification en dépendent.

## Trois systèmes, un seul code

Le kit tourne sous macOS, Windows et Linux, sans droits d'administrateur. Une matrice GitHub Actions le prouve. Avant d'écrire une ligne, se demander ce qu'elle fait sous Windows.

- Chemins : `pathlib` partout, jamais de séparateur écrit en dur. Le dossier personnel d'un étudiant peut contenir des espaces et des accents.
- Encodage : toujours `encoding="utf-8"` à l'ouverture d'un fichier. La sortie console est réglée en UTF-8 au démarrage.
- Fins de ligne : réglées par `.gitattributes`. Une empreinte d'état ne dépend pas des fins de ligne.
- Aucun appel à un interpréteur de commandes, aucun script `.sh` ou `.bat` dans le parcours de l'étudiant.
- git peut manquer : le kit tourne aussi depuis une archive décompressée. Toute lecture de l'état git prévoit ce cas.
- Aucune dépendance ne se compile à l'installation : un portable sans droits d'administrateur n'a pas de compilateur.

## Les traces

- Liste fermée de champs, format versionné. Un champ nouveau, comme une sorte de trace nouvelle, se décide dans la spec, pas dans le code.
- Un fichier par exécution, nommé par son horodatage et un suffixe aléatoire. Jamais de fichier commun qu'on complète.
- Avant toute écriture : le chemin du dossier personnel, le nom d'utilisateur du système et tout motif de clé sont remplacés.
- Une trace ne contient jamais une clé, ni la signature d'une autorisation, ni l'en-tête qui la porte.
- La trace s'écrit même quand l'exécution échoue ou est interrompue.

## Tests

- Un test par règle de ce fichier qui peut se vérifier par une machine.
- Les tests tournent sans réseau, sans clé, sans service tiers. Un garde-réseau fait échouer toute connexion hors de la machine ; les connexions locales restent permises.
- Chaque test a son propre faux dossier personnel : aucun ne lit ni n'écrit les clés réelles de la machine.
- Aucun test rouge livré « à faire passer » par les étudiants.

## Git

- Un commit par chantier, message en français, à l'infinitif.
- `git add` avec des chemins explicites. Jamais `-A`, jamais `-a`, jamais `.`.
- Ne pas pousser, ne pas créer de dépôt, ne pas modifier l'organisation, sauf si le prompt le demande.
- `equipe/`, `equipe.toml`, `README.md` et `JOURNAL.md` appartiennent aux équipes. Ils prennent leur forme définitive avant la création des dépôts d'équipe ; ensuite, le dépôt du kit n'y touche plus, et une nouveauté n'arrive que dans `kit/` (SPEC § 8, le gel).

## Fini, c'est quand

Un travail est fini quand la commande « Fini quand » du prompt rend le résultat attendu, et que `uv run pytest -q` puis `uv run kit controle --hors-ligne` rendent tous deux le code 0. Le compte rendu donne la sortie de ces commandes et la liste des fichiers créés ou modifiés. Un doute sur la spec se signale dans le compte rendu ; il ne se tranche pas en silence.
