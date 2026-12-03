# -*- coding: utf-8 -*-
"""
Arbitre de Tron Battle pour l'arène locale (outils/arene.py) : EXEMPLE COMPLET d'arbitre.

  python3 outils/arene.py entrainement/tron/bot.cpp entrainement/tron/versions/v4_fin_de_partie.cpp --joueurs 3 -n 20

Règles : grille 30 x 20, chaque joueur avance d'une case par tour (UP, RIGHT, DOWN, LEFT) et
laisse un mur derrière lui. Sortir de la grille ou entrer dans un mur élimine ; le ruban du
joueur éliminé disparaît. Les joueurs jouent l'un après l'autre (pas en même temps).
"""
from arene import ArbitreBase

W, H = 30, 20
DIRS = {"UP": (0, -1), "RIGHT": (1, 0), "DOWN": (0, 1), "LEFT": (-1, 0)}


class Arbitre(ArbitreBase):
    JOUEURS = (2, 4)
    LIMITE_PREMIER_TOUR_MS = 1000
    LIMITE_TOUR_MS = 100
    SIMULTANE = False          # chacun son tour, dans l'ordre des joueurs
    MAX_TOURS = 2000

    def __init__(self, nb_joueurs, rng):
        super().__init__(nb_joueurs, rng)
        cases = set()
        while len(cases) < nb_joueurs:
            cases.add((rng.randrange(W), rng.randrange(H)))
        self.depart = list(cases)
        rng.shuffle(self.depart)
        self.tete = list(self.depart)
        self.occupe = {c: j for j, c in enumerate(self.depart)}

    def entree_tour(self, j):
        lignes = [f"{self.n} {j}"]
        for k in range(self.n):
            if self.actif(k):
                lignes.append(f"{self.depart[k][0]} {self.depart[k][1]} {self.tete[k][0]} {self.tete[k][1]}")
            else:
                lignes.append("-1 -1 -1 -1")
        return "\n".join(lignes)

    def eliminer(self, j, cause):
        super().eliminer(j, cause)
        for c in [c for c, k in self.occupe.items() if k == j]:   # son ruban disparaît
            del self.occupe[c]

    def appliquer(self, sorties):
        elimines = {}
        for j, sortie in sorties.items():
            if sortie not in DIRS:
                elimines[j] = f"sortie invalide : {sortie!r}"
                continue
            dx, dy = DIRS[sortie]
            x, y = self.tete[j][0] + dx, self.tete[j][1] + dy
            if not (0 <= x < W and 0 <= y < H):
                elimines[j] = "sortie de grille"
            elif (x, y) in self.occupe:
                elimines[j] = "collision"
            else:
                self.tete[j] = (x, y)
                self.occupe[(x, y)] = j
        return elimines

    def fini(self):
        return len(self.actifs()) <= 1 or self.tour >= self.MAX_TOURS

    def scores(self):
        # Le classement vient de l'ordre d'élimination (géré par l'arène) ; à tour égal,
        # celui éliminé en dernier passe devant.
        ordre = list(self.elimine)
        return [ordre.index(j) if j in self.elimine else self.n for j in range(self.n)]
