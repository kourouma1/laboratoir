# AGENTS.md - Équipe « Don't Panic », ODC Champions 2026

Instructions pour les agents IA (Claude Code, Codex, Cursor…) et pour les coéquipiers qui
travaillent dans ce dépôt. À lire en entier avant de modifier quoi que ce soit.
Le plan de la journée est dans [PLAYBOOK.md](PLAYBOOK.md).

## Le contexte en 30 secondes

- **Épreuve** : qualifications nationales ODC Champions 2026 sur CodinGame, le 03/12/2026,
  09:00 → 15:00 UTC (le règlement annonce 09h-16h GMT+1). Jeu de type **Bot Programming**,
  jeu inconnu jusqu'à l'ouverture.
- **Classement** : TrueSkill (au moins 100 matchs par soumission, recalcul après la clôture).
  S'il y a des ligues, une ligue supérieure passe devant tout, quel que soit le score.
- **Objectif** : **1re équipe du pays** (une seule équipe qualifiée par pays).
- **Une seule soumission pour toute l'équipe** : chaque soumission ÉCRASE la précédente,
  même si elle est moins bonne, et remet le score dans l'incertitude.
- **Langage : C++17, un seul fichier** (`bot.cpp`). Python sert uniquement aux outils.

## Règles absolues (ne jamais les enfreindre)

1. **Ne jamais soumettre.** Ni `python3 outils/cg.py soumettre`, ni requête `POST .../submissions`,
   ni bouton « Soumettre » de l'IDE. Seul le **pilote** (un humain) soumet, après accord
   explicite. Un agent peut préparer la commande et l'afficher, jamais la lancer.
2. **Jamais pendant une promotion.** Si `cg.py progres` affiche `PROMOTION POSSIBLE` (ou la
   barre latérale du tableau de bord « Promotion possible »), personne ne soumet : cela annulerait
   la promotion. `cg.py soumettre` le vérifie et exige alors de taper `OUI PROMOTION`.
3. **Gel des 30 dernières minutes** : plus aucune soumission (le recalcul final juge la dernière).
4. **Jamais de secret dans le dépôt.** Le jeton CodinGame vit dans `~/.config/codingame/token`
   (créé par `cg.py connexion`, droits 600). Ne pas l'afficher, ne pas le copier, ne pas le
   committer. `donnees/`, `logs/`, `build/`, `tableau/donnees.js` ne sont jamais versionnés.
5. **Ne pas réécrire l'historique** : pas de `git push --force`, pas de `git reset --hard` sur
   `main`, ne jamais modifier ni supprimer un fichier de `versions/` (ce sont les archives).
6. **Ne pas modifier `outils/cible.json`** (il vise la compétition). Pour les jeux
   d'entraînement, utiliser l'option `--puzzle <id>` de `cg.py`.

## Organisation du dépôt

```
bot.cpp                  LE bot de la compétition (C++17, sections numérotées 1 à 8)
arbitre.py               règles du jeu pour l'arène locale (modèle à remplir le jour J)
jeu.json                 vraies limites de temps du jeu (rempli par outils/jour_j.py)
PLAYBOOK.md              plan de la journée, rôles, protocole de soumission
tests/*.txt              entrées réelles d'une partie (un fichier = une partie)
versions/                archives vNNN_HHMMSS.cpp, MEILLEURE.cpp, JOURNAL.md (ne pas modifier)
outils/cg.py             client de l'API Agent CodinGame (énoncé, tests, comparer, soumettre…)
outils/tester.py         compile (sanitizers + vitesse) et rejoue tests/ : plantages, temps, ECART
outils/arene.py          arène locale : duels entre versions sans quota (règles dans arbitre.py)
outils/sauver.py         archive une version : copie + journal + commit + étiquette git
outils/tableau.py        met à jour le tableau de bord (tableau/index.html, ouvert dans un navigateur)
outils/nouveau_jeu.py    prépare un jeu d'entraînement dans entrainement/<jeu>/
outils/jour_j.py         la commande du matin : contrôle, attente, énoncé, limites, tableau de bord
outils/prevol.py         contrôle complet (horloge, API, inscription, équipe, bot, git, machine)
modeles/arbitre_modele.py   modèle commenté d'arbitre
entrainement/tron/       exemple complet : bot (ligue Légende), arbitre.py, tests, versions
entrainement/ataxx/      exemple : lecture du plateau et contrôle ECART
```

## Installation sur une nouvelle machine

```bash
git clone <url du dépôt> && cd <dossier du dépôt>
g++ --version            # g++ avec C++17 (testé avec g++ 16)
python3 --version        # Python 3.10 ou plus, sans paquet externe
python3 outils/cg.py connexion    # chacun avec SON compte CodinGame (une fois)
python3 outils/tester.py --limite 50   # doit afficher « TOUT EST OK »
```

## Commandes essentielles

| Besoin | Commande |
|---|---|
| Le matin, tout préparer | `python3 outils/jour_j.py` |
| Tout vérifier (✕ = à corriger) | `python3 outils/prevol.py` |
| Corriger les limites de temps | `python3 outils/jour_j.py --limites <ms par tour> <ms 1er tour>` |
| Énoncé du jeu | `python3 outils/cg.py enonce` |
| Vérifier le bot (avant toute proposition) | `python3 outils/tester.py --limite <VRAIE limite en ms> --limite-premier <ms>` |
| Récupérer des entrées réelles | `python3 outils/cg.py test --extraire` |
| Duel local, sans quota, jusqu'à preuve | `python3 outils/arene.py bot.cpp versions/MEILLEURE.cpp --sprt` |
| Duel sur CodinGame (vrai arbitre) | `python3 outils/cg.py comparer bot.cpp -n 10 --top 2` |
| Archiver une version | `python3 outils/sauver.py "ce qui change"` |
| Où en est le bot | `python3 outils/cg.py progres` |
| Tableau de bord | `python3 outils/tableau.py --suivre 60` puis ouvrir `tableau/index.html` |

`tester.py` et `cg.py soumettre` lisent les **vraies** limites dans `jeu.json` ; `--limite`
ne sert qu'à les remplacer (vraie limite de l'énoncé, jamais le budget du bot).
`cg.py soumettre` exige `OUI PROMOTION` pendant une promotion et `OUI GEL` dans les 30 dernières minutes.

## Règles du code C++ (`bot.cpp`)

- Un seul fichier, C++17 standard, **aucune bibliothèque externe**. Garder la ligne
  `#pragma GCC optimize(...)` en tête et la structure en sections numérotées (1 à 8).
  Les sections à adapter à chaque jeu sont marquées `>>> A ADAPTER <<<` (1, 4, 5 et 6).
- **Budget de temps = 50 % de la limite** (`TEMPS_TOUR_MS`, `TEMPS_PREMIER_TOUR_MS`). Le
  serveur a des ralentissements : sur Tron, 80 ms puis 65 ms pour 100 ms ont donné des timeouts.
- Dans toute boucle de recherche, vérifier `CHRONO.fini()` **souvent** (au moins toutes les
  32 positions), et garder une réponse prête avant de chercher plus loin.
- **Ne jamais planter** : pas de pointeurs bruts, index vérifiés, `actionSecours()` toujours
  valide, `try/catch` autour du tour. `tester.py` compile avec AddressSanitizer et UBSan.
- Chaque sortie se termine par `endl` (vide le tampon). Débogage sur `cerr` uniquement (`DBG`).
- **Si l'arbitre donne la liste des coups légaux**, la comparer à celle que génère le bot et
  écrire `ECART …` sur `cerr` en cas de différence : `tester.py` échoue alors. C'est ce qui a
  révélé un plateau lu à l'envers sur Ataxx (l'énoncé disait « de bas en haut », c'était l'inverse).
  À la racine, jouer un coup **de la liste de l'arbitre**.
- Noms et commentaires en **français**, comme le reste du code.

## Méthode : quand une version est-elle meilleure ?

Les critères, dans l'ordre (détaillés dans le tableau de bord, section « Qualité des versions ») :

1. **Fiable** : `tester.py` affiche `TOUT EST OK` (aucun plantage, aucun ECART, aucun timeout). Éliminatoire.
2. **Marge de temps** : pire tour sous 60 % de la limite. Éliminatoire au-delà de 80 %.
3. **Plus forte en duel** : `arene.py` puis `cg.py comparer` disent `NOUVEAU MEILLEUR`
   (risque de hasard sous 5 %). « Pas de différence prouvée » veut dire : on garde l'ancienne.
4. **Résultat dans l'arène CodinGame**, après soumission : confirmation seulement.

Un agent qui propose une soumission doit montrer : la sortie de `tester.py` avec la vraie
limite, et le verdict du duel. Sans les deux, la réponse est « ne pas soumettre ».

## Travailler à plusieurs sur ce dépôt

- `main` appartient au **pilote** : c'est lui qui archive (`sauver.py`) et soumet.
- Les autres travaillent sur une branche à leur nom (`git switch -c prenom/idee`), testent
  avec `tester.py` et `arene.py`, puis poussent leur branche et préviennent le pilote.
- `sauver.py` crée des commits et des étiquettes `<jeu>-vNNN` : ne le lancer que sur `main`
  (sinon les numéros se chevauchent entre machines).
- Avant de travailler : `git pull --rebase`. Ne jamais pousser `donnees/`, `logs/` ni `build/`.

## Leçons déjà apprises (ne pas les réapprendre le jour J)

- Les timeouts arrivent sur le serveur, pas en local : budget à 50 % et chrono vérifié souvent.
- L'énoncé peut se tromper sur l'orientation ou l'ordre des entrées : vérifier sur une vraie
  partie (`cg.py test --extraire`) et contrôler les écarts avec l'arbitre.
- Une idée « évidemment meilleure » ne l'est souvent pas : sur Tron, les versions v5, v6, v7
  et v8 n'ont pas été prouvées plus fortes que la v4, qui est montée seule en Légende.
- Un petit gain ne se prouve pas en une journée : 15 Elo demandent ~2 500 paires tranchées.
  On cherche les gros gains (50 Elo et plus) et on laisse `arene.py --sprt` décider quand arrêter.
- Soumettre tôt une version simple et valide (moins de 45 min après l'ouverture), puis améliorer.
