# SPEC : kit de démarrage Agentic Payments

Semaine du 14 au 18 décembre 2026. Version 1, du 27 novembre 2026.

**Marqueurs.** [Décision] : arbitré par Adrien, avec la date. [Fait] : vérifié, avec la source et la date de lecture. [Hypothèse] : à confirmer, et par quoi. Tout le reste est une proposition du chef de projet, qui devient décision quand Adrien valide cette spec.

**Publiable.** Cette spec vit à la racine du dépôt du kit, que les étudiants liront. Elle ne décrit pas le déroulé de la semaine et n'annonce rien de ce qui s'y fera au-delà du kit lui-même.

**Ce qui change depuis la version 0.** Les traces de paiement portent leurs événements dans un schéma de journal fixe (§ 7.1). Le lot 0 est accepté, et le calendrier des lots suivants est mis à jour (§ 10).

**Portée.** Le socle : installer, contrôler, créer un portefeuille de test, et faire aboutir un paiement entre un acheteur et un vendeur, d'abord sans réseau, puis sur un réseau de test. L'agent qui paie arrive au lot 2, spécifié dans la version suivante.

**Origine.** [Décision, 21/11/2026] Un kit sert de base de travail aux étudiants, inspiré de celui de la semaine AllergyLab (`efrei-lxp-2026-11-allergylab-kit`). Cette spec suit le plan de la sienne, section par section. Ce qui ne dépendait pas du thème est repris : une commande unique, un contrôle d'installation, des secrets hors du dépôt, des traces écrites par le kit, une matrice sur trois systèmes.

**Vocabulaire.**

- **Vendeur** : un service web dont une ressource est payante. Sans paiement, il répond par le code HTTP 402 et dit ce qu'il attend.
- **Acheteur** : le programme qui demande la ressource, reçoit le 402, signe une autorisation de paiement et redemande.
- **Facilitator** : le service auquel le vendeur confie la vérification de l'autorisation et son règlement. C'est le mot du protocole x402, on le garde.
- **Portefeuille** : une clé privée et l'adresse qui en découle. Ici, toujours un portefeuille de test, créé par le kit.
- **Réseau de test** : un réseau public dont les jetons n'ont aucune valeur. **Réseau local** : le réseau de poche du kit, qui tient sur la machine et ne demande aucune connexion.
- **Reçu** : ce que le vendeur renvoie quand le paiement est réglé.
- **Événement** : une étape d'un appel payant, écrite au journal : la demande, le paiement, la livraison.
- **Trace** : ce que le kit écrit à chaque exécution. **État** : une copie datée du travail de l'équipe.

## 1. Le scénario qui juge

Une salle d'étudiants de fin de cycle ingénieur et de mastère 2, à l'aise en Python ou en JavaScript, portables personnels sous macOS, Windows ou Linux, droits d'administrateur non garantis [Décision, 20/11/2026]. Un wifi d'école dont on ne sait rien [Hypothèse]. En une heure au plus, réserve comprise, chacun a le kit qui tourne et a vu un paiement aboutir sur le réseau local. Au-delà d'une heure, la semaine est abîmée. Le même paiement sur le réseau de test ne demande ensuite qu'un portefeuille doté.

Chaque exigence de cette spec sert ce scénario ou la collecte des traces (§ 7). Ce qui ne sert ni l'un ni l'autre n'entre pas dans le kit.

| Minute | Étape | Commande |
|---|---|---|
| 0 | Cloner le dépôt public, sans compte ni mot de passe | `git clone …` |
| 10 | Installer | `uv run kit installer` |
| 20 | Créer ses deux portefeuilles | `uv run kit portefeuille creer acheteur`, puis `uv run kit portefeuille creer vendeur` |
| 25 | Doter l'acheteur sur le réseau local | `uv run kit portefeuille doter acheteur 5 --reseau local` |
| 27 | Contrôler | `uv run kit controle` |
| 30 | Voir un paiement aboutir | `uv run kit essai` |
| 35 | Réserve de vingt-cinq minutes pour les machines qui résistent (§ 3) | |

## 2. Prérequis et machine vierge

Deux outils, installés par chaque étudiant avant la semaine : **git** et **uv**. Ils en reçoivent la marche à suivre par mail. Node.js n'est pas requis.

Pourquoi uv. Il s'installe dans le dossier de l'utilisateur, de la même façon sur les trois systèmes, et il télécharge lui-même la bonne version de Python. Personne n'active d'environnement virtuel : toutes les commandes passent par `uv run`. Un animateur seul n'a qu'une procédure à dépanner.

« Machine vierge », dans toute cette spec : un système avec git et uv, sans Python, sans cache uv, sans aucun fichier du kit.

- Python 3.12, version figée dans le dépôt.
- Dépendances figées par un fichier de verrouillage versionné. Une équipe ajoute une bibliothèque par `uv add`, une personne à la fois.
- Aucune dépendance ne se compile à l'installation : un portable sans droits d'administrateur n'a pas de compilateur. La matrice le prouve (§ 9).
- Consigne de clonage : dans le dossier personnel, hors des dossiers synchronisés (OneDrive, iCloud).

Le kit est en Python. Le protocole, lui, est du HTTP : une équipe qui préfère TypeScript écrit son acheteur ou son vendeur dans ce langage et le branche sur le même facilitator. Le kit ne l'empêche pas et ne le porte pas.

## 3. Quand une machine ou le réseau résiste

1. **Étudiant arrivé sans les prérequis.** uv s'installe en une commande. Sans git, il télécharge l'archive ZIP du dépôt : le kit tourne aussi depuis un dossier qui n'est pas un dépôt git, et les traces notent alors l'absence de commit.
2. **Machine qui échoue encore à la trente-cinquième minute.** Binôme jusqu'à la pause, et on répare à ce moment-là.
3. **Réseau absent ou filtré.** Le réseau local est le repli de tout le reste : il ne demande ni connexion, ni jeton, ni service tiers. Une salle sans wifi travaille quand même.
4. **Prévu, sans date.** Un fichier `.devcontainer` qui ouvre le kit dans le navigateur, sur une machine distante (GitHub Codespaces), avec le même verrouillage et les mêmes commandes.

Origines réseau. L'installation télécharge depuis GitHub et PyPI. Le réseau de test ajoute le facilitator public, un point d'accès au réseau pour lire un solde, et le faucet, dans un navigateur. [Hypothèse] le wifi de la salle les laisse passer. Parade : un partage de connexion, ou le réseau local.

## 4. Les commandes

Une seule entrée, `uv run kit`. `uv run kit` seul affiche cette liste. Chaque commande rend le code 0 quand tout va bien, 1 sinon. Une erreur s'affiche en une ou deux phrases : ce qui ne va pas, puis quoi faire. `--detail` montre la trace Python.

| Commande | Ce qu'elle fait | Lot |
|---|---|---|
| `uv run kit installer` | Installe Python et les dépendances. Ne demande rien. Se relance sans risque. | 0 |
| `uv run kit controle` | Vérifie l'installation point par point. Chaque ligne en échec dit quoi faire. Dernière ligne : `RÉUSSITE` (code 0) ou `ÉCHEC` (code 1). `--hors-ligne` ne sort pas de la machine. | 0 |
| `uv run kit cle` | Enregistre ou remplace la clé du modèle. Aucune commande des lots 0 et 1 ne l'exige. | 0 |
| `uv run kit pousser` | Envoie les traces vers le dépôt de l'équipe : les enregistre, récupère le travail des coéquipiers, pousse. Ne force jamais, ne touche à aucun autre fichier. | 0 |
| `uv run kit portefeuille` | `creer`, `adresse`, `solde`, `doter` (§ 5.1). | 1a |
| `uv run kit facilitator` | Lance le facilitator de poche du réseau local (§ 5.3). | 1a |
| `uv run kit vendeur` | Lance le service payant de l'équipe, sur la machine seulement (§ 5.4). | 1a |
| `uv run kit payer <url>` | Demande une ressource, paie si elle est payante, affiche la réponse et le reçu. Écrit une trace. | 1a |
| `uv run kit essai` | Joue la boucle entière d'une seule commande (§ 5.5). Écrit une trace. | 1a |

Ce que `controle` vérifie :

- identifiant d'équipe valide (§ 7.2) ;
- `traces/` inscriptible ;
- aucun secret dans un fichier du dépôt (§ 7.2) ;
- les traces pas encore poussées sont signalées. C'est une ligne d'information : elle ne fait jamais échouer le contrôle ;
- à partir du lot 1a : les deux portefeuilles existent, le réseau choisi est dans la liste fermée, et l'essai sur le réseau local réussit ;
- à partir du lot 1b, quand le réseau choisi est le réseau de test et sauf `--hors-ligne` : le facilitator public répond et déclare ce réseau.

## 5. Ce que le kit fournit

```
kit/            fourni ; on n'y touche pas
equipe/         à écrire par l'équipe (§ 6)
traces/         écrit par le kit, versionné (§ 7)
local/          l'état du réseau local de cette machine ; jamais versionné
equipe.toml     identifiant de l'équipe
JOURNAL.md      journal de bord de l'équipe
README.md       les commandes, puis les rubriques que l'équipe remplit
```

### 5.1 Les portefeuilles

- `uv run kit portefeuille creer <rôle>` tire une clé au hasard sur la machine et affiche l'adresse. Deux rôles à la livraison : `acheteur` et `vendeur`.
- `creer` n'écrase jamais un portefeuille existant : il le dit et rend le code 1.
- La clé se range hors du dépôt, dans le dossier personnel (`.agentic-paiements/portefeuilles/`). Une clé qui n'est pas dans l'arbre de travail ne peut pas partir dans un commit, même par `git add .` [Décision, 20/11/2026 : aucune clé dans un dépôt].
- La clé n'est jamais affichée, jamais journalisée, jamais écrite dans une trace.
- Elle est rangée en clair. C'est un choix de simplicité qui ne vaut que parce que ces jetons n'ont aucune valeur ; le README le dit sans détour.
- Aucune commande n'importe une clé existante : un portefeuille personnel n'a rien à faire dans ce kit.
- `adresse` affiche l'adresse d'un rôle. Une adresse est publique : elle se donne, se colle, s'écrit dans un fichier.
- `solde` lit le solde d'un rôle sur le réseau choisi.
- `doter` crédite un rôle sur le réseau local. Sur le réseau de test, il affiche l'adresse à doter et la marche à suivre ; il ne demande rien à personne à ta place.

### 5.2 Deux réseaux, liste fermée

| Nom | Ce que c'est | Règlement | Lot |
|---|---|---|---|
| `local` | le réseau de poche du kit | facilitator de poche, sur la machine | 1a |
| `base-sepolia` | un réseau de test public, avec un USDC de test | facilitator public | 1b |

- [Décision, 20/11/2026] Aucun fonds réel. Le kit refuse tout réseau hors de cette liste, et aucun identifiant de réseau principal n'apparaît dans son code. Ajouter un réseau se décide dans la spec.
- Le réseau se choisit par `--reseau` ; par défaut, celui de `equipe/reglages.toml`, livré sur `local`.
- [Fait, documentation de Coinbase Developer Platform, extrait lu le 21/11/2026] le facilitator public `https://x402.org/facilitator` est gratuit, sans clé, et ne sert que des réseaux de test, dont Base Sepolia. L'adresse du facilitator est un réglage : en changer ne demande aucune ligne de code.
- [Fait, même source] quand le jeton est l'USDC, l'acheteur signe une autorisation, et c'est le facilitator qui soumet la transaction et en paie les frais. [Hypothèse, que le lot 1b prouve] un portefeuille d'acheteur n'a donc besoin que d'USDC de test, sans autre jeton.
- D'un réseau à l'autre, le code de l'acheteur et du vendeur ne change pas : seuls changent le nom du réseau et l'adresse du facilitator.

### 5.3 Le facilitator de poche

- `uv run kit facilitator` lance sur la machine un service qui tient le rôle du facilitator pour le réseau `local`. Il vérifie l'autorisation signée comme le ferait le réseau de test, puis règle en écrivant dans un registre (`local/registre.json`) au lieu d'une chaîne.
- Il parle la même interface que le facilitator public : vérifier, régler, dire ce qu'il sait faire.
- Il refuse ce que le réseau de test refuserait : une signature qui ne vient pas du payeur, un solde insuffisant, une autorisation expirée ou pas encore valable, une autorisation déjà réglée. Chaque refus dit sa raison.
- Le registre est un fichier lisible : les soldes par adresse, les autorisations réglées. On peut l'ouvrir, et le supprimer pour repartir de zéro.
- Son code est court : c'est aussi la façon la plus simple de voir ce que fait un facilitator.
- Limite assumée : ce n'est pas une chaîne. Il ne modélise ni les frais, ni les délais d'un vrai réseau.

### 5.4 Le vendeur et l'acheteur d'exemple

- `equipe/vendeur.py`, une trentaine de lignes : un service web avec une route gratuite et une route payante, dont le prix est écrit dans `equipe/reglages.toml`. `uv run kit vendeur` le lance. Il n'écoute que sur la machine (127.0.0.1).
- `equipe/acheteur.py`, une vingtaine de lignes : une fonction `payer(url)` qui demande, reçoit le 402, signe avec le portefeuille `acheteur`, redemande. `uv run kit payer <url>` l'appelle.

**Le contrat.** `payer(url)` rend un résultat en quatre champs. Le reste du kit ne connaît que cette fonction et l'application du vendeur.

| Champ | Valeurs |
|---|---|
| `statut` | `paye`, `gratuit`, `refuse` ou `erreur` |
| `contenu` | ce que le vendeur a rendu ; vide sinon |
| `recu` | montant, jeton, réseau, destinataire, identifiant du paiement, transaction s'il y en a une ; vide sinon |
| `motif` | la raison d'un refus ou d'une erreur, en une phrase ; vide sinon |

Le kit s'appuie sur la bibliothèque officielle du protocole pour Python [Fait, page du paquet `x402` sur PyPI, extrait lu le 21/11/2026 : elle fournit le client, le serveur et le facilitator]. Sa version est figée par le verrouillage. Le kit n'ajoute aucun garde-fou à ceux qu'elle active par défaut, et n'en retire aucun.

### 5.5 L'essai

`uv run kit essai` joue la boucle entière d'une seule commande. Il lance le vendeur d'exemple et, sur le réseau local, le facilitator de poche ; il paie une fois ; il vérifie le 402 puis le 200 ; il compare les soldes avant et après ; il arrête ce qu'il a lancé. Dernière ligne : `RÉUSSITE` (code 0) ou `ÉCHEC` (code 1), avec la cause.

`--reseau base-sepolia` joue le même essai sur le réseau de test et affiche la transaction (lot 1b).

### 5.6 Les tests

`uv run pytest`, tous verts à la livraison, sans réseau, sans clé, sans service tiers.

- Un garde-réseau fait échouer tout test qui tenterait une connexion hors de la machine. Les connexions locales restent permises : la boucle de paiement en a besoin, et Windows aussi.
- Chaque test a son propre faux dossier personnel et son propre registre : aucun ne lit ni n'écrit les portefeuilles réels de la machine.
- Un test par règle de `CLAUDE.md` qu'une machine peut vérifier.
- Ils couvrent les portefeuilles (clé hors du dépôt, jamais affichée, jamais écrasée), la liste fermée des réseaux, chaque refus du facilitator de poche, la boucle locale de bout en bout, les traces (écrites même en cas d'erreur, sans secret, sans collision de noms), et quatre pièges d'environnement : un chemin avec espaces et accents, l'affichage des accents dans la console Windows, les fins de ligne, un dossier sans git.

Le kit ne livre aucun test rouge « à faire passer ».

## 6. Ce que le kit laisse à faire

| À l'équipe | Où | État à la livraison |
|---|---|---|
| Ce que son service vend, et à quel prix | `equipe/vendeur.py`, `equipe/reglages.toml` | une route d'exemple |
| Ce que son acheteur demande et accepte de payer | `equipe/acheteur.py` | une fonction d'exemple |
| La documentation | `README.md`, `JOURNAL.md` | titres seuls |

Un fichier par sujet : quatre personnes qui modifient le même fichier, c'est un conflit git par heure.

La suite s'annonce en séance. Ce dépôt n'en dit rien.

## 7. Les traces

Les traces se collectent pendant la semaine, jamais après, et le kit les produit seul.

### 7.1 Ce qui s'écrit, et quand

| Déclencheur | Écrit dans | Contenu |
|---|---|---|
| chaque `kit payer`, chaque `kit essai` | `traces/paiements/<jour>/` | les champs communs à toutes les traces, puis `evenements` : la liste des événements de l'appel, au schéma ci-dessous |
| chaque état nouveau de `equipe/` | `traces/etats/<empreinte>/` | copie de `vendeur.py`, `acheteur.py`, `reglages.toml` |

Chaque trace cite l'empreinte de l'état qui l'a produite, le commit git s'il y en a un, et la version de son propre format. L'écriture a lieu même si l'exécution échoue ou est interrompue.

**Le schéma d'un événement.** Chaque événement est un objet JSON aux champs fixes. Leurs noms sont en anglais : c'est un format d'échange, que d'autres outils que le kit savent lire.

| Champ | Contenu |
|---|---|
| `ts` | horodatage UTC, à la milliseconde |
| `event` | `request`, `payment` ou `delivery` ; `refund` et `policy` sont réservés |
| `call_id` | identifiant de l'appel, tiré par l'acheteur et transmis au vendeur |
| `agent_id` | l'identifiant d'équipe et le rôle, par exemple `accueil/acheteur` ; jamais un nom |
| `payer`, `payee` | l'adresse qui paie, l'adresse qui reçoit |
| `resource` | le point d'accès appelé |
| `scheme` | le schéma de paiement du protocole ; `exact` dans cette version |
| `network` | l'identifiant du réseau |
| `asset`, `amount` | le jeton et le montant, en unités lisibles |
| `payment_status` | l'état du paiement, dans les termes du protocole |
| `tx_hash` | la transaction de règlement, s'il y en a une |
| `http_status`, `delivery` | le code HTTP ; la livraison : `delivered`, `timeout` ou `error` |
| `latency_ms` | la durée de l'appel |
| `response_sha256` | l'empreinte de la réponse, vide si rien n'a été livré |
| `detail` | texte libre : un message d'erreur, une précision |

Un champ sans objet pour un événement reste vide. Un `kit payer` qui aboutit écrit trois événements : la demande qui reçoit le 402, le paiement, la livraison.

### 7.2 Rien qui porte un nom, aucun secret

- L'équipe s'appelle `accueil` (avant la constitution des équipes) ou `equipe-` suivi d'un nombre de 1 à 19. Tout autre identifiant fait échouer `controle`. Le kit ne connaît pas le nombre d'équipes, qui dépend d'un effectif encore inconnu.
- Les champs forment une liste fermée. Ni nom d'utilisateur, ni nom de machine, ni auteur git.
- Avant toute écriture, le chemin du dossier personnel, le nom d'utilisateur du système et tout motif de clé de modèle sont remplacés, champ `detail` compris. Un test le vérifie.
- Une trace ne contient jamais une clé, ni la signature d'une autorisation, ni l'en-tête qui la porte.
- La recherche d'un secret dans le dépôt se fait de deux façons : par motif pour une clé de modèle, dont la forme se reconnaît ; par comparaison exacte avec les clés de la machine pour un portefeuille, parce qu'une transaction a la même forme qu'une clé.
- [Hypothèse, à trancher par Adrien] l'adresse d'un portefeuille de test figure dans la trace : un journal de paiements sans adresses ne prouve rien. C'est un identifiant technique, durable pour une machine, qui ne porte aucun nom ; sur le réseau de test, il est de toute façon public.
- Limite assumée : le texte libre. On signe en équipe, jamais d'un prénom. Aucune machine ne le vérifie.

### 7.3 Sans conflit

Un fichier par exécution, nommé par son horodatage et un suffixe aléatoire. Aucun fichier commun que chacun complète : plusieurs machines poussent leurs traces sans se gêner. Les synthèses se recalculent, elles ne se stockent pas.

### 7.4 Jusqu'à l'animateur

`traces/` est versionné et part à chaque `git push`. Le maillon faible est là : pousser reste un geste humain. Trois parades :

- `uv run kit pousser` ramène l'envoi des traces à une commande, fait les gestes git dans le bon ordre, et recommence si un coéquipier a poussé entre-temps ;
- `controle` signale les traces pas encore poussées ;
- un rituel de fin de demi-journée, à la main de l'animateur.

Contrat de collecte : tout ce qu'il faut pour documenter le travail d'une équipe se trouve à des chemins fixes dans son dépôt. `traces/`, `JOURNAL.md` (une phrase par jour, signée de l'équipe), `equipe.toml`. Les noms, les photos et les citations attribuées vivent ailleurs.

### 7.5 Dit aux étudiants

Le README explique en clair ce que le kit enregistre, champ par champ, où, et à quoi cela servira. Le kit ne collecte rien en douce.

## 8. Dépôts, clés, mises à jour

Reprise du fonctionnement de la semaine AllergyLab : des propositions, sauf mention.

- **Le dépôt du kit est public, et le kit s'y développe directement.** Tout commit est lu, messages de commit compris. Un clone sans authentification est une condition du scénario.
- **Un dépôt privé par équipe**, dans l'organisation `sprint-dojo`, créé à partir du kit avant la semaine. Leur nombre n'est pas fixé. Publier son travail est une décision qui appartient à l'équipe.
- **La frontière.** Rien du dépôt privé de production pédagogique n'entre ici : ni sujet, ni corrigé, ni remote partagé.
- **Les correctifs et les nouveautés en cours de semaine** arrivent par une fusion ordinaire ; les équipes n'ont qu'un `git pull` à faire. Cela passe sans conflit parce que chacun reste chez soi : les équipes ne touchent pas à `kit/`, et le kit ne touche pas aux fichiers des équipes.
- **Le gel.** Les fichiers des équipes (`equipe/`, `equipe.toml`, `README.md`, `JOURNAL.md`) prennent leur forme définitive avant la création des dépôts d'équipe : tout ce que le kit doit dire aux étudiants dans le README y est à ce moment-là. Ensuite, une nouveauté n'arrive plus que dans `kit/`.
- **La clé du modèle.** [Décision, 20/11/2026] un espace de travail, une clé et une cagnotte par équipe. La clé vit hors du dépôt, dans le dossier personnel. Elle ne sert qu'à partir du lot 2.
- **Les jetons de test.** Chacun dote son portefeuille au faucet du réseau de test ; l'animateur tient une réserve pour ceux que le faucet fait attendre.

## 9. Critère de fin

**Lot 0.** Sur une machine vierge :

```
git clone https://github.com/sprint-dojo/<dépôt du kit>
cd <dépôt du kit>
uv run kit installer
uv run kit controle --hors-ligne
uv run pytest
```

- `installer` rend le code 0 sans rien demander.
- `controle` finit par `RÉUSSITE` et rend le code 0.
- `pytest` est vert.

**Lot 1a.** À la suite :

```
uv run kit portefeuille creer acheteur
uv run kit portefeuille creer vendeur
uv run kit portefeuille doter acheteur 5 --reseau local
uv run kit controle --hors-ligne
uv run kit essai --reseau local
```

- `essai` montre le 402, le paiement signé, le règlement, le 200 et les soldes avant et après ; il finit par `RÉUSSITE`, et `traces/paiements/` contient une trace valide de plus.
- Contre-épreuves : sans portefeuille, `controle` finit par `ÉCHEC` et nomme la cause ; avec un solde insuffisant, `essai` finit par `ÉCHEC` et nomme la cause ; une autorisation présentée deux fois au facilitator de poche n'est réglée qu'une fois ; un réseau hors liste est refusé.

**Lot 1b.** Avec un portefeuille d'acheteur doté sur le réseau de test : `uv run kit essai --reseau base-sepolia` finit par `RÉUSSITE`, la transaction se retrouve sur un explorateur public du réseau de test, le solde de l'acheteur a baissé du prix et celui du vendeur a monté d'autant.

**Sur trois systèmes.** Une matrice GitHub Actions, un job par système (macOS, Windows, Linux), rejoue les commandes des lots 0 et 1a avec le seul Python que uv télécharge, sans cache, à chaque push. Elle échoue si une dépendance doit être compilée. Elle ne touche à aucun service tiers. C'est le seul moyen de prouver Windows et Linux sans avoir les machines sous la main.

## 10. Lots et calendrier proposé

| Lot | Contenu | Accepté au plus tard |
|---|---|---|
| 0 | Socle repris d'AllergyLab : `installer`, `controle`, `cle`, `pousser`, traces d'états, tests, matrice | accepté le 27 novembre |
| 1a | Portefeuilles, facilitator de poche, vendeur et acheteur d'exemple, `payer`, `essai`, traces de paiement | lundi 30 novembre |
| 1b | La même boucle sur le réseau de test, avec le facilitator public | mercredi 2 décembre |
| 2 | L'agent qui paie, spécifié dans la version suivante | lundi 7 décembre |

Si le temps manque, on sacrifie dans cet ordre : `solde` sur le réseau de test (un explorateur public le donne), puis la commande `facilitator` à part (l'essai le lance lui-même). Jamais `controle`, jamais les traces de paiement, jamais le réseau local.

Reporté sans date : le `.devcontainer`.

## 11. Hypothèses encore ouvertes

1. Le wifi de la salle laisse passer GitHub, PyPI, le facilitator public et le faucet.
2. Un portefeuille d'acheteur n'a besoin que d'USDC de test. Le lot 1b le prouve.
3. Le faucet public sert une salle entière : sa limite s'applique par adresse, pas par adresse IP. Rapporté par une source secondaire d'octobre 2026 citant l'éditeur du faucet : 20 USDC par adresse et par réseau toutes les deux heures, sans compte. À constater.
4. Toutes les dépendances existent en paquets précompilés pour les trois systèmes et Python 3.12.
5. Écouter sur 127.0.0.1 ne déclenche aucune demande du pare-feu sous Windows.
6. Le facilitator public et le point d'accès qui sert à lire un solde tiennent la charge d'une salle. Sinon, leur adresse se change dans les réglages.
7. L'adresse d'un portefeuille de test peut figurer dans une trace (§ 7.2).
8. Des équipes voudront TypeScript : le protocole le permet, le kit ne le porte pas.
9. Le terminal intégré de VS Code suffit pour pousser sur un dépôt d'équipe privé, sur les trois systèmes.

## 12. Hors périmètre de cette version

- L'agent qui paie, et tout appel à un modèle.
- Tout réseau autre que les deux de la liste, et tout service hébergé ailleurs que sur la machine.
- La création des dépôts d'équipe, les invitations, l'attribution des accès.
- La grille d'évaluation et la note.
