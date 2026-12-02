#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Test local du mode « fin de partie » de Tron.

L'adversaire trace un mur qui coupe la grille ; notre bot joue (vraiment, tour par tour)
jusqu'à être bloqué. On mesure combien de cases il remplit une fois séparé, par rapport
à la taille de sa zone à ce moment-là (le maximum théorique).

  python3 entrainement/tron/simu_remplissage.py build/bot_vitesse
"""
import subprocess
import sys

W, H = 30, 20
DIRS = {"UP": (0, -1), "RIGHT": (1, 0), "DOWN": (0, 1), "LEFT": (-1, 0)}


def chemin_adversaire(variante):
    """Le mur : descend en x=mur, puis part à droite sur la dernière ligne."""
    mur = 12 + variante
    p = [(mur, y) for y in range(H)] + [(x, H - 1) for x in range(mur + 1, W)]
    return p


def zone(occupe, x, y):
    vu, pile = set(), [(x, y)]
    while pile:
        cx, cy = pile.pop()
        for dx, dy in DIRS.values():
            n = (cx + dx, cy + dy)
            if 0 <= n[0] < W and 0 <= n[1] < H and n not in occupe and n not in vu:
                vu.add(n)
                pile.append(n)
    return len(vu)


def partie(exe, depart, variante):
    adv = chemin_adversaire(variante)
    occupe = set()
    moi = depart
    occupe.add(moi)
    i_adv = 0
    occupe.add(adv[0])
    bot = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, text=True, bufsize=1)
    tours = separe_au = zone_au_moment = 0
    remplies_apres = 0
    pire_ms = 0.0
    try:
        while True:
            bot.stdin.write(f"2 0\n{depart[0]} {depart[1]} {moi[0]} {moi[1]}\n"
                            f"{adv[0][0]} {adv[0][1]} {adv[i_adv][0]} {adv[i_adv][1]}\n")
            bot.stdin.flush()
            coup = bot.stdout.readline().strip()
            if coup not in DIRS:
                break
            dx, dy = DIRS[coup]
            n = (moi[0] + dx, moi[1] + dy)
            if not (0 <= n[0] < W and 0 <= n[1] < H) or n in occupe:
                break                                   # bloqué : fin
            moi = n
            occupe.add(moi)
            tours += 1
            if separe_au:
                remplies_apres += 1
            # L'adversaire avance d'une case (s'il le peut).
            if i_adv + 1 < len(adv) and adv[i_adv + 1] not in occupe:
                i_adv += 1
                occupe.add(adv[i_adv])
            # Séparés ? (le mur est fini et nous sommes du côté gauche)
            if not separe_au and i_adv >= H - 1 and moi[0] < adv[0][0]:
                separe_au = tours
                zone_au_moment = zone(occupe, *moi)
    finally:
        bot.stdin.close()
        err = bot.stderr.read()
        bot.wait()
    for l in err.splitlines():
        if "] " in l and " ms" in l and l.startswith("[T"):
            pire_ms = max(pire_ms, float(l.split("] ")[1].split(" ms")[0]))
    return tours, separe_au, zone_au_moment, remplies_apres, pire_ms, "remplissage" in err


def main():
    exe = sys.argv[1]
    print(f"{'départ':>9} {'mur x':>5} {'tours':>5} {'séparé au tour':>14} {'zone':>5} "
          f"{'remplies':>8} {'gâchis':>6} {'pire ms':>7}")
    total_zone = total_rempli = 0
    for depart, variante in (((3, 10), 0), ((1, 1), 2), ((6, 15), 1), ((2, 18), 3)):
        tours, sep, z, r, ms, mode = partie(exe, depart, variante)
        if sep:
            total_zone += z
            total_rempli += r
        gachis = f"{z - r}" if sep else "-"
        print(f"{str(depart):>9} {12 + variante:>5} {tours:>5} {sep or 'jamais':>14} {z or '-':>5} "
              f"{r if sep else '-':>8} {gachis:>6} {ms:7.1f}" + ("" if mode else "  (mode fin de partie non utilisé)"))
    if total_zone:
        print(f"\nRemplissage : {total_rempli}/{total_zone} cases ({100 * total_rempli / total_zone:.1f} %)")


if __name__ == "__main__":
    main()
