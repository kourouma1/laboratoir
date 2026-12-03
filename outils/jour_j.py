#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LA commande du matin : on la lance, on va chercher un café, tout est prêt à l'ouverture.

  python3 outils/jour_j.py                  # contrôle, attente de l'ouverture, énoncé, limites, tableau de bord
  python3 outils/jour_j.py --limites 50 1000   # fixer (ou corriger) les limites à la main

Ce que fait la commande, dans l'ordre :
  1. outils/prevol.py --rapide (contrôle complet) ;
  2. empêche la mise en veille de la machine (si systemd-inhibit existe) ;
  3. attend l'ouverture de la compétition (compte à rebours) ;
  4. télécharge l'énoncé (enonce.md) et le format des entrées (enonce_entrees.txt) ;
  5. trouve les limites de temps dans l'énoncé et les écrit dans jeu.json
     (tester.py et cg.py soumettre les utilisent ensuite tout seuls) ;
  6. lance le tableau de bord (tableau.py --suivre 60) s'il ne tourne pas déjà ;
  7. affiche la suite exacte, avec les valeurs à mettre dans bot.cpp.
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cg  # noqa: E402

RACINE = cg.RACINE
JEU = os.path.join(RACINE, "jeu.json")


def ecrire_limites(tour, premier, joueurs=None, source=""):
    jeu = cg.charger_jeu()
    jeu["limite_tour_ms"] = tour
    jeu["limite_premier_tour_ms"] = premier
    if joueurs:
        jeu["joueurs_min"], jeu["joueurs_max"] = joueurs
    jeu["fixe_le"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    jeu["source"] = source
    with open(JEU, "w", encoding="utf-8") as f:
        json.dump(jeu, f, ensure_ascii=False, indent=2)
        f.write("\n")
    print(f"  jeu.json : {tour:g} ms par tour, {premier:g} ms au 1er tour"
          + (f", {joueurs[0]} à {joueurs[1]} joueurs" if joueurs else ""))


def trouver_limites(enonce):
    """Cherche « Response time per turn ≤ 50 ms » et « first turn ≤ 1000 ms » (ou en français)."""
    tour = premier = None
    phrases = []
    for ligne in enonce.splitlines():
        propre = ligne.replace("`", "").replace("*", "")
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(ms|milli\w*|s\b|sec\w*)", propre, re.I)
        if not m or not re.search(r"time|temps|répon|respon|limit", propre, re.I):
            continue
        valeur = float(m.group(1).replace(",", "."))
        if not m.group(2).lower().startswith(("ms", "milli")):
            valeur *= 1000                                    # en secondes
        if re.search(r"first|premier|initial|1st|1er", propre, re.I):
            premier = premier or valeur
        elif re.search(r"per turn|each turn|par tour|chaque tour|turn", propre, re.I):
            tour = tour or valeur
        else:
            continue
        phrases.append(ligne.strip())
    return tour, premier, phrases


def empecher_veille():
    if not shutil.which("systemd-inhibit"):
        print("  ! Mise en veille : désactivez-la à la main pour la journée.")
        return
    p = subprocess.Popen(["systemd-inhibit", "--what=idle:sleep:handle-lid-switch", "--who=ODC",
                          "--why=Compétition ODC : ne pas mettre en veille", "sleep", "36000"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    time.sleep(1)
    if p.poll() is None:
        print("  ✓ Mise en veille bloquée pour 10 h (fermer le capot ne l'endort plus).")
    else:
        print("  ! Mise en veille : impossible de la bloquer, désactivez-la dans les réglages.")


def attendre_ouverture():
    while True:
        r = cg.requete("GET", cg.chemin_cible())
        reste = r.get("starts_in_seconds")
        if r.get("status") != "upcoming" or not reste or reste <= 0:
            return r
        debut = datetime.datetime.fromisoformat(r["start"].replace("Z", "+00:00")).astimezone()
        h, m = divmod(int(reste) // 60, 60)
        print(f"\r  Ouverture à {debut:%H:%M} : encore {h} h {m:02d} min   ", end="", flush=True)
        time.sleep(min(60, max(5, reste - 5)) if reste > 70 else max(2, reste / 2))


def lancer_tableau():
    r = subprocess.run(["pgrep", "-af", "tableau.py"], capture_output=True, text=True)
    suivis = [l for l in r.stdout.splitlines() if "--suivre" in l]
    if any("--puzzle" not in l for l in suivis):
        print("  ✓ Tableau de bord : déjà en suivi de la compétition.")
        return
    if suivis:
        print("  ! Un suivi d'ENTRAÎNEMENT tourne encore : arrêtez-le (pkill -f 'tableau.py --puzzle').")
    os.makedirs(os.path.join(RACINE, "logs"), exist_ok=True)
    journal = open(os.path.join(RACINE, "logs", "tableau.log"), "a", encoding="utf-8")
    subprocess.Popen([sys.executable, "-u", os.path.join(RACINE, "outils", "tableau.py"), "--suivre", "60"],
                     stdout=journal, stderr=subprocess.STDOUT, cwd=RACINE, start_new_session=True)
    print(f"  ✓ Tableau de bord lancé (journal : logs/tableau.log). Ouvrir : {os.path.join(RACINE, 'tableau', 'index.html')}")


def main():
    ap = argparse.ArgumentParser(description="La commande du matin du jour J")
    ap.add_argument("--limites", nargs=2, type=float, metavar=("TOUR_MS", "PREMIER_MS"),
                    help="fixer les limites à la main (vraies limites de l'énoncé)")
    ap.add_argument("--sans-attente", action="store_true", help="ne pas attendre l'ouverture")
    args = ap.parse_args()

    if args.limites:
        ecrire_limites(args.limites[0], args.limites[1], source="saisie manuelle")
        return

    print("\n  === 1. Contrôle ===")
    subprocess.run([sys.executable, os.path.join(RACINE, "outils", "prevol.py"), "--rapide"])
    print("\n  === 2. Machine ===")
    empecher_veille()

    print("\n  === 3. Ouverture ===")
    r = cg.requete("GET", cg.chemin_cible()) if args.sans_attente else attendre_ouverture()
    print(f"\n  ✓ Compétition : {r.get('title')} ({r.get('status')})")
    time.sleep(3)                         # laisser le serveur publier l'énoncé

    print("\n  === 4. Énoncé ===")
    for essai in range(10):
        try:
            cg.cmd_enonce(argparse.Namespace())
            break
        except cg.ErreurAPI as e:
            print(f"  (énoncé pas encore disponible : {e} ; nouvel essai dans 10 s)")
            time.sleep(10)
    chemin = os.path.join(RACINE, "enonce.md")
    enonce = open(chemin, encoding="utf-8").read() if os.path.exists(chemin) else ""

    print("\n  === 5. Limites de temps ===")
    tour, premier, phrases = trouver_limites(enonce)
    r = cg.requete("GET", cg.chemin_cible())
    joueurs = (r.get("players_min"), r.get("players_max")) if r.get("players_min") else None
    for p in phrases:
        print(f"    énoncé : {p}")
    if tour and premier:
        ecrire_limites(tour, premier, joueurs, source="énoncé (détection automatique)")
        print("  -> VÉRIFIEZ ces deux valeurs dans enonce.md. Corriger : python3 outils/jour_j.py --limites T P")
    else:
        print("  ✕ Limites NON trouvées dans l'énoncé. Lisez-les et fixez-les :")
        print("      python3 outils/jour_j.py --limites <ms par tour> <ms au 1er tour>")

    print("\n  === 6. Tableau de bord ===")
    lancer_tableau()

    print("\n  === 7. La suite (PLAYBOOK.md) ===")
    t = f"{tour / 2:g}" if tour else "<moitié de la limite>"
    p = f"{premier / 2:g}" if premier else "<moitié de la limite du 1er tour>"
    print(f"""  1. Lire enonce.md À TROIS, en entier (entrées, sorties, fin de partie, ligues).
  2. bot.cpp, section 1 : TEMPS_TOUR_MS = {t} ; TEMPS_PREMIER_TOUR_MS = {p}
     puis sections 4 (lecture, voir enonce_entrees.txt), 5 (règles), 6 (évaluation).
  3. python3 outils/tester.py            (les limites viennent de jeu.json)
  4. python3 outils/cg.py test --extraire  (vraies entrées dans tests/), puis tester.py de nouveau
  5. PILOTE : python3 outils/cg.py soumettre "v1 valide"   -> objectif : moins de 45 min après l'ouverture
  6. En parallèle : une personne remplit arbitre.py (arène locale).""")


if __name__ == "__main__":
    main()
