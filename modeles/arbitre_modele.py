# -*- coding: utf-8 -*-
"""
MODÈLE D'ARBITRE pour l'arène locale (outils/arene.py).

À faire le jour J, une fois l'énoncé lu :
  1. cp modeles/arbitre_modele.py arbitre.py          (à côté de bot.cpp)
  2. Remplir les 5 parties marquées  >>> À ÉCRIRE <<<  en suivant l'énoncé (enonce.md).
     Astuce : la simulation de bot.cpp (section 5) contient déjà les règles ; un LLM peut
     traduire l'énoncé en arbitre en quelques minutes (prompt type dans PLAYBOOK.md).
  3. Vérifier l'arbitre : le bot doit jouer des parties complètes sans « sortie invalide »
       python3 outils/arene.py bot.cpp bot.cpp -n 4
     (un bot contre lui-même : toutes les paires doivent être « pareil » ou presque).
  4. Comparer deux versions :
       python3 outils/arene.py bot.cpp versions/MEILLEURE.cpp -n 40

Règle d'or : TOUT le hasard passe par self.rng (jamais random.xxx directement). C'est ce qui
permet de rejouer EXACTEMENT la même partie pour les deux versions d'une paire.

Exemple complet et testé : entrainement/tron/arbitre.py
"""
from arene import ArbitreBase


class Arbitre(ArbitreBase):
    # >>> À ÉCRIRE (1/5) : les constantes de l'énoncé <<<
    JOUEURS = (2, 2)               # (min, max) joueurs par partie
    LIMITE_PREMIER_TOUR_MS = 1000  # VRAIES limites de l'énoncé (pas le budget du bot)
    LIMITE_TOUR_MS = 50
    SIMULTANE = True               # True : tous les joueurs répondent, puis on applique tout
                                   # False : chacun son tour (appliquer reçoit un seul joueur)
    MAX_TOURS = 200

    def __init__(self, nb_joueurs, rng):
        super().__init__(nb_joueurs, rng)   # fournit self.n, self.rng, self.tour, self.elimine
        # >>> À ÉCRIRE (2/5) : créer la carte et l'état de départ, avec self.rng <<<
        self.score = [0] * nb_joueurs

    def entree_initiale(self, j):
        # >>> À ÉCRIRE (3/5) : les lignes d'initialisation envoyées UNE fois au joueur j <<<
        # (chaîne vide si l'énoncé n'en a pas). Exactement le format de l'énoncé.
        return ""

    def entree_tour(self, j):
        # >>> À ÉCRIRE (3/5 suite) : les lignes envoyées au joueur j à CHAQUE tour <<<
        # Attention à la perspective : « moi » = j (beaucoup de jeux renvoient d'abord ses propres unités).
        raise NotImplementedError("entree_tour")

    def lignes_attendues(self, j):
        # Nombre de lignes que le joueur j doit répondre ce tour-ci (souvent 1).
        return 1

    def appliquer(self, sorties):
        """sorties = {joueur: texte de sa réponse} (plusieurs lignes séparées par \\n si besoin).

        >>> À ÉCRIRE (4/5) : valider et appliquer les actions, faire avancer le jeu. <<<
        Renvoie {joueur: cause} pour les joueurs éliminés pendant ce tour, par exemple
        {1: "sortie invalide : 'MOVE 99 99'"}. Les timeouts sont gérés par l'arène.
        """
        raise NotImplementedError("appliquer")

    def fini(self):
        # >>> À ÉCRIRE (5/5) : condition de fin de partie <<<
        return len(self.actifs()) <= 1 or self.tour >= self.MAX_TOURS

    def scores(self):
        # Score final de chaque joueur (plus haut = mieux). L'arène classe d'abord les joueurs
        # non éliminés, puis les éliminés du plus tardif au plus précoce, puis par ce score.
        return self.score
