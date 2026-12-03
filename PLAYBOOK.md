# Plan de bataille - Qualifications ODC Champions 2026 (03/12)

Objectif : **1er du pays**. Une seule équipe se qualifie.

## Organisation des fichiers

```
bot/
├── bot.cpp              ← LE fichier soumis, en C++17 (tout est dedans)
├── PLAYBOOK.md          ← ce plan
├── tests/*.txt          ← entrées de test (une partie par fichier)
├── outils/tester.py     ← à lancer AVANT chaque soumission (compile + détecteurs d'erreurs + chrono)
├── outils/sauver.py     ← sauvegarde + journal des versions
├── outils/cg.py         ← client de l'API Agent CodinGame (tests, soumission, classement)
├── outils/arene.py      ← ARÈNE LOCALE : duels entre versions, sans quota (règles dans arbitre.py)
├── arbitre.py           ← règles du jeu pour l'arène locale (modèle à remplir le jour J)
├── jeu.json             ← vraies limites de temps du jeu (rempli par outils/jour_j.py)
├── outils/jour_j.py     ← LA commande du matin (contrôle, attente, énoncé, limites, tableau)
├── outils/prevol.py     ← contrôle complet en une commande
├── build/               ← exécutables compilés par tester.py
├── logs/                ← journaux JSON des parties de test (créé par cg.py)
└── versions/            ← copies datées, MEILLEURE.cpp, JOURNAL.md
```

## Rôles (à fixer ce soir)

| Rôle | Qui | Mission |
|---|---|---|
| **Pilote** | ___ | SEUL à soumettre sur CodinGame. Tient `versions/` et le journal. |
| **Agent IA** | ___ | Ouvre le bouton **Agent** au-dessus de l'IDE, branche l'API au LLM, fait tourner les boucles code → soumission → résultats. |
| **Analyste** | ___ | Regarde les replays des défaites, le classement, et ce que font les meilleurs. Donne les idées. |

Règle d'or : **une soumission écrase la précédente, même si elle est moins bonne.**
Personne d'autre que le pilote ne soumet.

## Le matin (avant l'ouverture) : UNE commande

```bash
git pull --rebase
python3 outils/jour_j.py
```

Elle contrôle tout (`prevol.py` : horloge, connexion, inscription, équipe, bot, git, alimentation),
bloque la mise en veille, attend l'ouverture, télécharge l'énoncé, **trouve les limites de temps
et les écrit dans `jeu.json`** (tester.py et soumettre les utilisent tout seuls), lance le tableau
de bord et affiche les valeurs à mettre dans `bot.cpp`. Vérifier les limites lues dans l'énoncé ;
les corriger au besoin : `python3 outils/jour_j.py --limites <ms par tour> <ms 1er tour>`.

Pendant la journée : `python3 outils/prevol.py` après chaque gros changement (✕ = à corriger).
Plan B réseau : partage de connexion du téléphone prêt, chargeur branché.

## Déroulé de la journée (H0 = ouverture de la session)

| Quand | Quoi |
|---|---|
| H0 - 0h15 | Lire l'énoncé **à trois, en entier**. Noter : entrées, sorties, temps limites, conditions de victoire. Ouvrir le bouton Agent. |
| 0h15 - 0h45 | Adapter les sections 4 (lecture) et 1 (temps limites) de `bot.cpp`. Stratégie `GLOUTON` avec une évaluation simple. **Soumettre vite** pour monter les premières ligues. |
| 0h45 - 1h30 | **Écrire `arbitre.py`** (une personne + le LLM, voir « Arène locale ») pendant que les autres rendent `simuler()` fidèle. |
| 1h30 - 2h45 | Améliorer `evaluer()` ; chaque idée est jugée dans l'arène locale (40 paires en quelques minutes). Passer en `BEAM` dès que la simulation est fiable. |
| 2h45 - 4h45 | Améliorations guidées par les replays. Une idée = une version = un test. |
| 4h45 - 5h30 | Dernières améliorations **sûres** uniquement. |
| **5h30 - 6h00** | **GEL.** La meilleure version stable est soumise et on n'y touche plus. Le recalcul final jugera la dernière soumission. |

Durée : l'API annonce **6 h** (09:00 → 15:00 UTC), le règlement 7 h (09h → 16h GMT+1).
Le plan suit les 6 h ; si l'épreuve dure vraiment 7 h, décaler le gel d'1 h.

Si l'épreuve a des **ligues** (Bois → Bronze → …) : chaque promotion peut ajouter des règles.
**Relire l'énoncé à chaque promotion.**

## API Agent : `outils/cg.py`

Le jour J, **les instructions du bouton « Agent » au-dessus de l'IDE font foi** : vérifier
qu'elles indiquent la même API (`https://www.codingame.com/api/v1`) et noter l'identifiant
de la compétition.

**Ce soir (chaque membre, 2 minutes) :**
```
python3 outils/cg.py connexion        # lien à ouvrir dans le navigateur connecté à CodinGame
python3 outils/cg.py moi              # doit afficher votre pseudo
```
Entraînement (sans toucher à la cible de demain) : un bot Tron Battle complet est prêt dans
`entrainement/tron/bot.cpp`. Il montre le squelette adapté à un vrai jeu, avec un alpha-beta et
une évaluation Voronoi. Il a gagné 6 parties sur 6 contre le boss de la ligue Bois 2.
```
python3 outils/tester.py --source entrainement/tron/bot.cpp --limite 100 --limite-premier 100
python3 outils/cg.py --puzzle tron-battle test --code entrainement/tron/bot.cpp --extraire
python3 outils/cg.py --puzzle tron-battle serie 5 --adv boss --code entrainement/tron/bot.cpp
```

**Demain, dès l'ouverture :**
```
# public_id déjà trouvé : odc-2026-qualifications-moj684 (début 09:00 UTC, fin 15:00 UTC d'après l'API)
python3 outils/cg.py cible odc-2026-qualifications-moj684
python3 outils/cg.py enonce           # -> enonce.md + enonce_entrees.txt (à donner au LLM)
```

**Pendant l'épreuve :**

| Commande | Usage |
|---|---|
| `test --extraire` | 1 partie de test ; sauve les vraies entrées dans `tests/` pour `tester.py` |
| `test --adv boss` / `--adv <agent_id>` | contre le boss ou un joueur précis (`adversaires` donne les agent_id) |
| `comparer bot.cpp -n 10 --top 2` | nouvelle version contre `MEILLEURE.cpp` sur les mêmes parties, avec verdict chiffré (2 parties de test par paire) |
| `serie 20` | 20 parties de `bot.cpp` contre **notre soumission actuelle** : > ~55 % = probablement meilleur |
| `soumettre "msg"` | lance `tester.py`, demande `OUI`, soumet, sauvegarde la version |
| `progres --suivre` | % des matchs de classement, score, rang, ligue, boss |
| `combats` | bilan victoires/défaites + game_id des défaites |
| `log <game_id>` | déroulé texte d'une partie (pour comprendre une défaite) |
| `classement --pays XX` | classement national (code pays à 2 lettres) |
| `limites` | quotas restants (typiquement 5 soumissions / 5 min, 10 tests / min) |

Seul le **pilote** utilise `soumettre`. Les autres membres peuvent lancer `test` et `serie`.
Les quotas sont comptés **par utilisateur** : répartir les séries entre les membres.

Pour brancher Claude Code directement sur l'API, CodinGame fournit une « skill »
(voir `https://www.codingame.com/llms.txt`). Elle est optionnelle : `cg.py` suffit.

**Quarts de finale (Coding Escape)** : l'API refuse ce type d'épreuve et les agents ne doivent
pas la jouer à votre place. Ce sera à vous de réfléchir.

## Tableau de bord : `tableau/index.html`

```
python3 outils/tableau.py --suivre 60      # laisser tourner (cible de cible.json)
```
Puis ouvrir `tableau/index.html` (double-clic) et cocher « Actualisation auto ». Onglets : vue
d'ensemble (place, score contre boss, courbe), combats (défaites + replays), classement (ligue,
autour de nous, **pays**), analyses avant soumission (comparer + tester.py), versions.
Tout reste local : le jeton ne quitte pas la machine.

## La dernière heure (ne pas se faire dépasser au dernier moment)

L'an dernier, l'équipe était 1re jusqu'à 30 min de la fin, puis une équipe l'a dépassée. Ce qui se passe
en général : une équipe soumet une version forte TARD ; ses matchs de placement la font monter
pendant les dernières minutes, puis le recalcul après la clôture confirme. On ne peut pas l'empêcher,
mais on peut le VOIR venir et être prêt.

1. **Surveiller** le tableau de bord, carte « Rivaux du pays » : un rival avec des matchs sous 100 %
   vient de soumettre (alerte « ! » aussi dans la barre latérale). Son score n'est pas stable.
2. **Mesurer au lieu de deviner** : `python3 outils/cg.py serie 10 --adv <agent_id du rival>`
   (commande prête dans le tableau). Sous 50 % de victoires contre lui, l'avance au classement
   est fragile : il passera devant quand ses matchs seront joués.
3. **Avoir toujours une version de réserve prouvée plus forte** (arène + comparer), prête à
   soumettre, dès 2h avant la fin. Une version soumise à H-1h a le temps de jouer ses ~100 matchs ;
   à H-30 min, non (et `soumettre` exige alors `OUI GEL`).
4. **Décider à H-1h, pas à H-10 min** :
   - 1er avec une marge ET plus de 50 % contre chaque rival en match direct : ne plus toucher.
   - 1er de justesse, ou sous 50 % contre un rival : soumettre la version de réserve maintenant.
   - Derrière : soumettre la meilleure version prouvée maintenant ; après, il est trop tard.
5. Ne pas paniquer pendant le placement d'un rival : son score monte et descend. Ce qui compte,
   c'est le match direct et le score final après recalcul.

## Protocole de soumission (à suivre à chaque fois)

0. **Arène locale d'abord** (gratuit, rapide) : `python3 outils/arene.py bot.cpp versions/MEILLEURE.cpp --sprt`.
   On ne passe à l'étape 2 (quotas de l'API) que si l'arène dit « NOUVEAU MEILLEUR ».
1. `python3 outils/cg.py test --extraire` sur quelques parties → des cas réels dans `tests/`.
2. `python3 outils/cg.py comparer bot.cpp -n 10 --top 2` → la nouvelle version contre
   `versions/MEILLEURE.cpp`, sur les **mêmes parties** (même carte, même adversaire).
   Soumettre **seulement** si le verdict dit « NOUVEAU MEILLEUR » et 0 timeout/plantage.
   « Pas de différence prouvée » → relancer avec plus de paires, ou garder la version actuelle.
3. `python3 outils/cg.py soumettre "ce qui change"` (lance `tester.py` et sauvegarde tout seul).
   Sans l'API : `tester.py`, `sauver.py "…" --soumis`, puis copier-coller dans l'IDE.
4. **Attendre la fin des ~100 matchs** (`progres --suivre`) avant de juger.
5. Si c'est mieux que la meilleure version : `python3 outils/sauver.py "rang X" --meilleure`.
   Sinon : `cp versions/MEILLEURE.cpp bot.cpp` puis resoumettre.

## Versions (git)

Chaque `sauver.py` et chaque `cg.py soumettre` crée un commit git + une étiquette `<jeu>-vNNN`
(`competition-vNNN` pour `bot.cpp`), et `--meilleure` déplace l'étiquette `<jeu>-meilleure`.
```
git log --oneline                          # historique
git tag -l "competition-*"                 # versions de la compétition
git diff competition-v003 competition-v004 -- bot.cpp    # qu'est-ce qui a changé ?
cp versions/MEILLEURE.cpp bot.cpp          # revenir à la meilleure version
```
Nouveau jeu d'entraînement : `python3 outils/nouveau_jeu.py <pretty_id>` (dossier, énoncé, v001).

## Leçons de l'entraînement Ataxx (à appliquer demain dès la 1re partie)

1. **Ne pas croire l'énoncé sur l'orientation** : l'énoncé disait « de bas en haut », c'était
   l'inverse. Le bot jouait sur un plateau retourné et perdait tous ses pions.
2. **Si l'arbitre donne la liste des coups légaux : la comparer à la nôtre, texte par texte**
   (pas seulement le nombre : un plateau retourné a le même nombre de coups). Écrire `ECART` sur
   stderr en cas de différence : `tester.py` refuse alors la soumission.
3. **Toujours jouer un coup de la liste de l'arbitre** (jamais de coup illégal).
4. **`--limite` de `tester.py` = la VRAIE limite de l'énoncé**, le bot utilise la moitié.

## Comment devenir 1er (ce qui fait la différence)

1. **Ne jamais planter et ne jamais dépasser le temps.** Un timeout ou une segmentation
   fault = partie perdue. `tester.py` compile avec AddressSanitizer + UBSan + contrôle des
   index : il donne la ligne fautive au lieu d'un plantage muet. Le chrono coupe la
   recherche à ~50 % de la limite (à l'entraînement, limite 100 ms : timeouts à 80 ms puis à 65 ms, le serveur a des à-coups de ~50 ms). Vérifier le chrono SOUVENT dans les boucles de recherche. `try/catch` rattrape les exceptions, PAS les segfaults.
2. **La simulation doit coller aux règles.** Une recherche sur une simulation fausse
   prend des décisions fausses. Tester `simuler()` sur des tours réels.
3. **L'évaluation, c'est le cerveau.** Gros poids pour ce qui fait gagner (score réel),
   petits poids pour les heuristiques (distance, contrôle de zone, etc.).
4. **Ne pas oublier l'adversaire.** Une fois que la base marche : simuler un coup adverse
   simple (glouton) dans `simuler()`.
5. **Règles C++ pour ne pas planter et aller vite :**
   - pas de pointeurs bruts ni de `new`/`delete` : `std::vector`, `std::array` ;
   - toujours vérifier un index avant `v[i]` quand il vient des entrées ou d'un calcul ;
   - `cout << … << endl` (le `endl` vide le tampon : sans lui, l'arbitre n'a rien reçu) ;
   - garder le `#pragma GCC optimize("O3…")` en tête du fichier (CodinGame compile sans -O) ;
   - pré-calculs au 1er tour dans `precalculer()` ; quand `Etat` est stable, remplacer les
     `vector` par des `std::array` de taille fixe pour des copies plus rapides ;
   - regarder `beam: profondeur N` dans les logs : si N reste à 1, la recherche manque de temps.
6. **Copier les bonnes idées des meilleurs** en regardant leurs replays : c'est autorisé.
   Échanger du code avec une autre équipe est **interdit**.

## Arène locale : `outils/arene.py` (duels sans quota)

L'API de CodinGame limite le nombre de parties ; l'arène locale non. Elle fait jouer deux versions
sur les **mêmes parties** (même graine : même carte, même place) et donne le même verdict que
`cg.py comparer`. Le résultat apparaît dans le tableau de bord (Analyses, Qualité des versions).

**Seules les règles changent d'un jeu à l'autre : elles vont dans `arbitre.py`.**

1. Remplir les 5 parties `>>> À ÉCRIRE <<<` de `arbitre.py` (modèle : `modeles/arbitre_modele.py`,
   exemple complet et testé : `entrainement/tron/arbitre.py`). Prompt pour le LLM :
   > Voici l'énoncé d'un jeu CodinGame et le modèle arbitre_modele.py. Écris arbitre.py :
   > les entrées envoyées doivent avoir EXACTEMENT le format de l'énoncé, dans la perspective
   > du joueur j ; tout le hasard passe par self.rng ; une action invalide élimine avec la cause
   > « sortie invalide : … ». Voici aussi la simulation de mon bot.cpp (section 5) pour les règles.
2. Vérifier : `python3 outils/arene.py bot.cpp bot.cpp -n 4` → parties complètes, 0 sortie invalide.
3. Comparer : `python3 outils/arene.py bot.cpp versions/MEILLEURE.cpp --sprt` (`--joueurs 3` si le jeu le permet).
   `--sprt` = test séquentiel des testeurs de moteurs d'échecs : il joue jusqu'à ce que ce soit
   **prouvé** (gain d'au moins 50 Elo, ou pas de gain), puis s'arrête. L'arène affiche aussi
   l'**écart estimé en Elo** avec son intervalle à 95 % : tant que l'intervalle contient 0, rien n'est prouvé.
   Ordres de grandeur (paires **tranchées**, les « pareil » ne comptent pas) : un gain de 100 Elo
   se voit en ~60 paires, 50 Elo en ~250, 15 Elo demanderait ~2 500 paires (impossible en 6 h : on vise les gros gains).
   **En direct** : tableau de bord, section Analyses (carte « Arène locale », mise à jour toutes les 10 s).
4. **Confirmer avec le vrai arbitre** (`cg.py comparer`) avant de soumettre : l'arène n'est juste
   que si `arbitre.py` l'est. Si l'arène et CodinGame ne sont pas d'accord, c'est `arbitre.py` qu'on corrige.

## Prompt type pour le LLM

> Voici l'énoncé complet d'un jeu CodinGame (bot programming) et mon bot C++ actuel.
> Le fichier est organisé en sections numérotées ; garde cette structure.
> Limite de temps : ___ ms par tour, ___ ms au 1er tour.
> Tâche : [adapter la lecture des entrées / rendre simuler() fidèle à la règle X /
> améliorer evaluer() pour …].
> Contraintes : un seul fichier, C++17 standard (aucune bibliothèque externe), garder le
> #pragma en tête, pas de pointeurs bruts, vérifier les index, ne jamais planter,
> toujours répondre avant la limite de temps (utiliser CHRONO.fini()), endl après chaque sortie.

Toujours relire et lancer `outils/tester.py` sur ce que le LLM produit avant de soumettre.
