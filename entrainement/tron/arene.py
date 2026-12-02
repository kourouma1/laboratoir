#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Arène LOCALE pour Tron : un arbitre qui fait jouer des bots compilés, sans l'API
(pas de quota, aussi rapide que votre machine).

Comparer deux versions sur les MÊMES parties (même carte, même place, mêmes adversaires) :
  python3 entrainement/tron/arene.py build/tron_v5 build/tron_v4 --adv build/tron_v4 --joueurs 3 -n 12

Pour chaque paire : la version testée joue une partie, puis la référence rejoue exactement
la même (positions de départ et place identiques). On compare leur classement final.
"""
import argparse
import math
import os
import random
import select
import subprocess
import time

W, H = 30, 20
DIRS = {"UP": (0, -1), "RIGHT": (1, 0), "DOWN": (0, 1), "LEFT": (-1, 0)}


class Bot:
    def __init__(self, exe):
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, bufsize=0)
        self.tampon = b""

    def demander(self, texte, limite_s):
        """Envoie l'entrée du tour ; renvoie (ligne, ms) ou (None, ms) si timeout/fin."""
        debut = time.perf_counter()
        try:
            self.p.stdin.write(texte.encode())
            self.p.stdin.flush()
        except (BrokenPipeError, OSError):
            return None, 0.0
        fd = self.p.stdout.fileno()
        while b"\n" not in self.tampon:
            reste = limite_s - (time.perf_counter() - debut)
            if reste <= 0:
                return None, (time.perf_counter() - debut) * 1000
            prets, _, _ = select.select([fd], [], [], reste)
            if not prets:
                return None, (time.perf_counter() - debut) * 1000
            morceau = os.read(fd, 4096)
            if not morceau:
                return None, (time.perf_counter() - debut) * 1000
            self.tampon += morceau
        ligne, self.tampon = self.tampon.split(b"\n", 1)
        return ligne.decode(errors="replace").strip(), (time.perf_counter() - debut) * 1000

    def fermer(self):
        try:
            self.p.kill()
            self.p.wait(timeout=2)
        except Exception:
            pass


def partie(exes, departs, limite_ms):
    """Joue une partie. Renvoie (rangs, causes) : rang 0 = vainqueur."""
    n = len(exes)
    bots = [Bot(e) for e in exes]
    tete = list(departs)
    vivant = [True] * n
    cases = [set([departs[i]]) for i in range(n)]
    occupe = {departs[i]: i for i in range(n)}
    elimines, causes = [], [""] * n
    tour = 0
    try:
        while sum(vivant) > 1 and tour < 2000:
            for j in range(n):
                if not vivant[j] or sum(vivant) <= 1:
                    continue
                lignes = [f"{n} {j}"]
                for k in range(n):
                    if vivant[k]:
                        lignes.append(f"{departs[k][0]} {departs[k][1]} {tete[k][0]} {tete[k][1]}")
                    else:
                        lignes.append("-1 -1 -1 -1")
                limite = (limite_ms if tour else max(limite_ms, 1000)) / 1000
                rep, ms = bots[j].demander("\n".join(lignes) + "\n", limite)
                cause = ""
                if rep is None:
                    cause = f"timeout ({ms:.0f} ms)"
                elif rep not in DIRS:
                    cause = f"sortie invalide : {rep!r}"
                else:
                    dx, dy = DIRS[rep]
                    nx, ny = tete[j][0] + dx, tete[j][1] + dy
                    if not (0 <= nx < W and 0 <= ny < H):
                        cause = "sortie de grille"
                    elif (nx, ny) in occupe:
                        cause = "collision"
                    else:
                        tete[j] = (nx, ny)
                        occupe[(nx, ny)] = j
                        cases[j].add((nx, ny))
                if cause:
                    vivant[j] = False
                    causes[j] = cause
                    elimines.append(j)
                    for c in cases[j]:                    # son ruban disparaît
                        occupe.pop(c, None)
                    bots[j].fermer()
            tour += 1
    finally:
        for b in bots:
            b.fermer()
    ordre = [j for j in range(n) if vivant[j]] + elimines[::-1]   # vainqueur d'abord
    rangs = [0] * n
    for r, j in enumerate(ordre):
        rangs[j] = r
    return rangs, causes


def departs_aleatoires(rng, n):
    pts = set()
    while len(pts) < n:
        pts.add((rng.randrange(W), rng.randrange(H)))
    pts = list(pts)
    rng.shuffle(pts)
    return pts


def proba_hasard(a, b):
    n = a + b
    return 1.0 if n == 0 else sum(math.comb(n, k) for k in range(a, n + 1)) / 2 ** n


def main():
    ap = argparse.ArgumentParser(description="Arène locale Tron : comparaison par paires")
    ap.add_argument("nouveau")
    ap.add_argument("reference")
    ap.add_argument("--adv", nargs="+", required=True, help="exécutable(s) des adversaires")
    ap.add_argument("--joueurs", type=int, default=2, choices=(2, 3, 4))
    ap.add_argument("-n", type=int, default=10, help="nombre de paires")
    ap.add_argument("--limite", type=float, default=100, help="ms par tour")
    ap.add_argument("--graine", type=int, default=2026)
    args = ap.parse_args()

    rng = random.Random(args.graine)
    a_mieux = b_mieux = egal = 0
    somme = {"nouveau": 0.0, "reference": 0.0}
    incidents = {"nouveau": 0, "reference": 0}
    print(f"  {args.n} paires, parties à {args.joueurs} joueurs, limite {args.limite:.0f} ms\n")
    for i in range(args.n):
        departs = departs_aleatoires(rng, args.joueurs)
        place = i % args.joueurs
        adversaires = [args.adv[k % len(args.adv)] for k in range(args.joueurs - 1)]
        res = {}
        for cle, exe in (("nouveau", args.nouveau), ("reference", args.reference)):
            exes = list(adversaires)
            exes.insert(place, exe)
            rangs, causes = partie(exes, departs, args.limite)
            res[cle] = (rangs[place], causes[place])
            somme[cle] += (args.joueurs - 1 - rangs[place]) / (args.joueurs - 1)
            if causes[place].startswith(("timeout", "sortie invalide")):
                incidents[cle] += 1
        ra, rb = res["nouveau"][0], res["reference"][0]
        if ra < rb:
            a_mieux += 1; verdict = "NOUVEAU mieux"
        elif ra > rb:
            b_mieux += 1; verdict = "REFERENCE mieux"
        else:
            egal += 1; verdict = "pareil"
        note = lambda c: f" ({c})" if c and not c in ("collision",) else ""
        print(f"  [{i + 1:>2}/{args.n}] place {place} départs {departs}  "
              f"NOUVEAU {ra + 1}ᵉ{note(res['nouveau'][1])}  REFERENCE {rb + 1}ᵉ{note(res['reference'][1])}  -> {verdict}")

    p_a, p_b = proba_hasard(a_mieux, b_mieux), proba_hasard(b_mieux, a_mieux)
    print(f"\n  Points moyens (1 = 1ᵉʳ, 0 = dernier) : NOUVEAU {somme['nouveau'] / args.n:.2f}  "
          f"REFERENCE {somme['reference'] / args.n:.2f}")
    print(f"  Paires : NOUVEAU mieux {a_mieux} | REFERENCE mieux {b_mieux} | pareil {egal}")
    print(f"  Timeouts / sorties invalides : NOUVEAU {incidents['nouveau']}  REFERENCE {incidents['reference']}")
    if incidents["nouveau"]:
        print("  VERDICT : NE PAS SOUMETTRE (timeouts ou sorties invalides).")
    elif p_a < 0.05:
        print(f"  VERDICT : NOUVEAU MEILLEUR (risque de hasard {100 * p_a:.1f} %).")
    elif p_b < 0.05:
        print(f"  VERDICT : NOUVEAU MOINS BON (risque de hasard {100 * p_b:.1f} %).")
    else:
        print(f"  VERDICT : PAS DE DIFFÉRENCE PROUVÉE (risque de hasard {100 * min(p_a, p_b):.0f} %).")


if __name__ == "__main__":
    main()
