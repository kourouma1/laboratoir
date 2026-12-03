# Laboratoire Bot Programming - Équipe « Don't Panic »

Environnement de l'équipe pour les **qualifications ODC Champions 2026** sur CodinGame
(épreuve *Bot Programming*, classement TrueSkill) : un squelette de bot en C++17 et les outils
pour le tester, le comparer, le soumettre et suivre son classement sans mauvaise surprise.

> Le plan de la journée est dans **[PLAYBOOK.md](PLAYBOOK.md)**.
> Les règles pour les agents IA et les coéquipiers sont dans **[AGENTS.md](AGENTS.md)**.

## Démarrage rapide

Prérequis : `g++` (C++17), Python 3.10 ou plus (aucun paquet à installer), un compte CodinGame.

```bash
git clone git@github.com:kourouma1/laboratoir.git
cd laboratoir
python3 outils/cg.py connexion      # chacun avec son propre compte (une seule fois)
python3 outils/prevol.py            # contrôle complet : tout doit être ✓ ou !
```

Le jeton CodinGame est rangé dans `~/.config/codingame/token`, **jamais dans le dépôt**.

## Le jour J

```bash
git pull --rebase
python3 outils/jour_j.py
```

Cette commande contrôle la machine, bloque la mise en veille, attend l'ouverture, télécharge
l'énoncé, écrit les limites de temps dans `jeu.json`, lance le tableau de bord et affiche la suite.

Ensuite, à chaque nouvelle version :

```bash
python3 outils/tester.py                                      # plantages, temps, écarts avec l'arbitre
python3 outils/arene.py bot.cpp versions/MEILLEURE.cpp --sprt # duel local jusqu'à preuve (Elo + SPRT)
python3 outils/cg.py comparer bot.cpp -n 10 --top 2           # duel sur CodinGame (vrai arbitre)
python3 outils/cg.py soumettre "ce qui change"                # PILOTE uniquement
```

On ne soumet que si `tester.py` dit **TOUT EST OK** et que le duel dit **NOUVEAU MEILLEUR**.

## Les outils

| Outil | Rôle |
|---|---|
| `outils/jour_j.py` | La commande du matin : contrôle, attente de l'ouverture, énoncé, limites, tableau de bord |
| `outils/prevol.py` | Contrôle complet : horloge, connexion, inscription, équipe, bot, git, alimentation |
| `outils/tester.py` | Compile le bot (avec détecteurs d'erreurs) et rejoue les parties de `tests/` |
| `outils/arene.py` | Arène locale : duels entre deux versions sur les mêmes parties, sans quota |
| `outils/cg.py` | Client de l'API CodinGame : énoncé, parties de test, comparaison, soumission, classement |
| `outils/sauver.py` | Archive une version : copie, journal, commit et étiquette git |
| `outils/tableau.py` | Met à jour le tableau de bord `tableau/index.html` (à ouvrir dans un navigateur) |
| `outils/nouveau_jeu.py` | Prépare un jeu d'entraînement dans `entrainement/<jeu>/` |

Le **tableau de bord** montre la place et le score, les combats et leurs replays, le classement
(ligue, voisins, pays), les analyses avant soumission et la **qualité de chaque version**.

## Organisation

```
bot.cpp              le bot de la compétition (C++17, un seul fichier, sections 1 à 8)
arbitre.py           règles du jeu pour l'arène locale (à remplir le jour J)
jeu.json             vraies limites de temps du jeu
tests/               entrées réelles de parties
versions/            archives des versions (ne pas modifier)
outils/              les outils ci-dessus
tableau/             le tableau de bord
modeles/             modèle d'arbitre commenté
entrainement/        jeux d'entraînement : Tron Battle (ligue Légende), Ataxx
```

## Les règles d'or

1. **Seul le pilote soumet.** Une soumission écrase celle de l'équipe, même si elle est moins bonne.
2. **Jamais pendant une promotion**, ni dans les 30 dernières minutes (`soumettre` le vérifie).
3. **Budget de temps du bot = 50 % de la limite** : le serveur a des ralentissements.
4. **Une version n'est meilleure que si un duel le prouve** (risque de hasard sous 5 %).
5. **Chaque version est archivée** avec `sauver.py` ; on peut toujours revenir à `versions/MEILLEURE.cpp`.
